#!/usr/bin/env python3
"""
event_ticket: Ticketmaster Discovery API で催しの受付状態を見張り、JSONで出力する。

買わない。押さえるべき瞬間を差し出すところまでが仕事で、決済とログインは人に残す。

使い方:
  python3 main.py '<JSON>'

  JSON: {"event": "催しの名前", "event_id": "", "country": "JP", "keyword": ""}
    event      必須。memo(event) の値。event_id が空ならこれで検索する
    event_id   Ticketmaster のイベントID。一度決まったら以後はこれで直に引く
    country    ISO 3166 の国コード（検索時のみ）
    keyword    検索語を event と変えたいときだけ

APIキーは環境変数 TICKETMASTER_API_KEY から読む（~/.mywant/config.yaml の
environments: に置く）。引数にもログにも出さない。

出力形式 (JSON):
{
  "event": "...", "event_id": "K8vZ...", "event_name": "...",
  "sale_state": "announced|presale|on_sale|closed|canceled|postponed|rescheduled|unknown",
  "opens_at": "2026-09-01T10:00:00Z", "closes_at": "...",
  "starts_at": "2026-10-03T19:00:00Z",
  "venue": "Tokyo Dome", "city": "Tokyo",
  "price_min": 8500, "price_max": 15000, "currency": "JPY",
  "ticket_url": "https://...", "image_url": "https://...",
  "seconds_to_open": 1234, "poll_seconds": 3600,
  "summary": "発売開始まで 20分（Tokyo Dome / 2026-10-03 19:00）",
  "error": ""
}
"""
import datetime
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

API_ROOT = "https://app.ticketmaster.com/discovery/v2"
TIMEOUT_SECONDS = 20

# 見張りの間隔。発売が近づくほど詰める — 張り込みは開く瞬間にだけ意味がある。
POLL_FAR = 3600      # 平時: 1時間
POLL_NEAR = 300      # 2時間前から: 5分
POLL_IMMINENT = 15   # 15分前から: 15秒


def report_progress(percentage, message=""):
    print(json.dumps({"_progress": percentage, "_message": message}, ensure_ascii=False), flush=True)


def emit(payload):
    print(json.dumps(payload, ensure_ascii=False), flush=True)


def error_out(message, **extra):
    emit({"error": message, "sale_state": "unknown", **extra})
    sys.exit(0)


def parse_args(argv):
    if not argv:
        error_out('使い方: python3 main.py \'{"event":"..."}\'')
    try:
        args = json.loads(argv[0])
    except json.JSONDecodeError as exc:
        error_out(f"引数がJSONではありません: {exc}")
    if not str(args.get("event", "")).strip() and not str(args.get("event_id", "")).strip():
        error_out("event か event_id のどちらかが要ります")
    return args


def api_key():
    key = os.environ.get("TICKETMASTER_API_KEY", "").strip()
    if not key:
        error_out("TICKETMASTER_API_KEY が未設定です "
                  "(~/.mywant/config.yaml の environments: に置いてください)")
    return key


def fetch(path, params):
    query = urllib.parse.urlencode({**params, "apikey": api_key()})
    request = urllib.request.Request(f"{API_ROOT}{path}?{query}",
                                     headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 401:
            error_out("TICKETMASTER_API_KEY が拒否されました (401)")
        if exc.code == 429:
            # 叩きすぎ。次のtickまで下がるだけで、失敗にはしない。
            emit({"error": "", "sale_state": "unknown", "poll_seconds": POLL_FAR,
                  "summary": "Ticketmaster のレート制限にかかりました"})
            sys.exit(0)
        error_out(f"Ticketmaster が {exc.code} を返しました")
    except urllib.error.URLError as exc:
        error_out(f"Ticketmaster に届きません: {exc.reason}")


# ── 検索 ─────────────────────────────────────────────────────────────────────

def find_event_id(args):
    """名前から催しを1件に絞る。近い順の先頭を採る。"""
    params = {
        "keyword": args.get("keyword") or args["event"],
        "size": 5,
        "sort": "date,asc",
    }
    if args.get("country"):
        params["countryCode"] = args["country"]

    data = fetch("/events.json", params)
    events = (data.get("_embedded") or {}).get("events") or []
    if not events:
        error_out(f"{params['keyword']} に当たる催しが見つかりませんでした")
    return events[0]


def get_event(event_id):
    return fetch(f"/events/{urllib.parse.quote(event_id)}.json", {})


# ── 取り出し ─────────────────────────────────────────────────────────────────

def dig(data, *path, default=None):
    current = data
    for key in path:
        if isinstance(current, list):
            current = current[key] if isinstance(key, int) and len(current) > key else None
        elif isinstance(current, dict):
            current = current.get(key)
        else:
            return default
        if current is None:
            return default
    return current


def parse_iso(value):
    """Ticketmaster の "2026-10-03T19:00:00Z" を aware な datetime に。"""
    if not value:
        return None
    try:
        return datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def active_presale(event, now):
    """いま開いている先行受付があればそれを返す。"""
    for presale in dig(event, "sales", "presales", default=[]) or []:
        start = parse_iso(presale.get("startDateTime"))
        end = parse_iso(presale.get("endDateTime"))
        if start and end and start <= now <= end:
            return presale
    return None


def next_presale(event, now):
    """これから開く先行受付のうち、いちばん早いもの。"""
    upcoming = []
    for presale in dig(event, "sales", "presales", default=[]) or []:
        start = parse_iso(presale.get("startDateTime"))
        if start and start > now:
            upcoming.append((start, presale))
    return min(upcoming, key=lambda pair: pair[0])[1] if upcoming else None


def derive_sale_state(event, now):
    """
    Discovery API が言えるのは「売っているか」までで、残席は言えない。
    残りわずか/完売を騙らず、言える範囲だけを状態にする。
    """
    status = (dig(event, "dates", "status", "code") or "").lower()
    if status in ("canceled", "cancelled"):
        return "canceled"
    if status == "postponed":
        return "postponed"
    if status == "rescheduled":
        return "rescheduled"

    public_start = parse_iso(dig(event, "sales", "public", "startDateTime"))
    public_end = parse_iso(dig(event, "sales", "public", "endDateTime"))

    if active_presale(event, now):
        return "presale"
    if public_start and now < public_start:
        return "announced"
    if public_end and now > public_end:
        return "closed"
    if status == "onsale":
        return "on_sale"
    if status == "offsale":
        return "closed"
    if public_start and now >= public_start:
        return "on_sale"
    return "unknown"


def next_opening(event, now, sale_state):
    """次に「開く」瞬間。張り込みの間隔はこれだけで決まる。"""
    if sale_state in ("on_sale", "presale"):
        return None
    upcoming = next_presale(event, now)
    candidates = []
    if upcoming:
        candidates.append(parse_iso(upcoming.get("startDateTime")))
    public_start = parse_iso(dig(event, "sales", "public", "startDateTime"))
    if public_start and public_start > now:
        candidates.append(public_start)
    candidates = [c for c in candidates if c]
    return min(candidates) if candidates else None


def poll_interval(seconds_to_open):
    if seconds_to_open is None:
        return POLL_FAR
    if seconds_to_open <= 15 * 60:
        return POLL_IMMINENT
    if seconds_to_open <= 2 * 3600:
        return POLL_NEAR
    return POLL_FAR


STATE_TEXT = {
    "announced":   "発売前",
    "presale":     "先行受付中",
    "on_sale":     "発売中",
    "closed":      "受付終了",
    "canceled":    "公演中止",
    "postponed":   "公演延期",
    "rescheduled": "日程変更",
    "unknown":     "不明",
}


def humanize_wait(seconds):
    if seconds is None or seconds <= 0:
        return ""
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes}分"
    hours = minutes // 60
    if hours < 24:
        return f"{hours}時間{minutes % 60}分"
    return f"{hours // 24}日"


def build_view(event, args, now):
    sale_state = derive_sale_state(event, now)
    opening = next_opening(event, now, sale_state)
    seconds_to_open = int((opening - now).total_seconds()) if opening else None

    venue = dig(event, "_embedded", "venues", 0, "name", default="") or ""
    city = dig(event, "_embedded", "venues", 0, "city", "name", default="") or ""
    starts_at = dig(event, "dates", "start", "dateTime", default="") or ""
    local_date = dig(event, "dates", "start", "localDate", default="") or ""
    local_time = dig(event, "dates", "start", "localTime", default="") or ""

    parts = [STATE_TEXT.get(sale_state, sale_state)]
    if seconds_to_open:
        parts[0] += f"（あと{humanize_wait(seconds_to_open)}）"
    where_when = " / ".join(p for p in [venue, f"{local_date} {local_time}".strip()] if p)
    if where_when:
        parts.append(where_when)

    # 中止は見張りの成功ではなく計画の失敗なので、error に載せて want を failed にする。
    error = "公演が中止されました" if sale_state == "canceled" else ""

    return {
        "event":       args.get("event", ""),
        "event_id":    event.get("id", ""),
        "event_name":  event.get("name", ""),
        "sale_state":  sale_state,
        "sale_state_text": STATE_TEXT.get(sale_state, sale_state),
        "opens_at":    opening.isoformat() if opening else "",
        "closes_at":   dig(event, "sales", "public", "endDateTime", default="") or "",
        "starts_at":   starts_at or f"{local_date}T{local_time}" if local_date else "",
        "local_date":  local_date,
        "local_time":  local_time,
        "venue":       venue,
        "city":        city,
        "price_min":   int(dig(event, "priceRanges", 0, "min", default=0) or 0),
        "price_max":   int(dig(event, "priceRanges", 0, "max", default=0) or 0),
        "currency":    dig(event, "priceRanges", 0, "currency", default="") or "",
        "ticket_url":  event.get("url", ""),
        "image_url":   dig(event, "images", 0, "url", default="") or "",
        "seconds_to_open": seconds_to_open if seconds_to_open is not None else 0,
        "poll_seconds": poll_interval(seconds_to_open),
        "summary":     " — ".join(parts),
        "error":       error,
    }


# 発売の何秒前に「まもなく発売」(timing opens_soon) を言うか。見張りは
# 数秒〜数分ごとに走るので、その中で残りがこれを切った最初の回に言う。
OPENS_SOON_SECONDS = 5 * 60


def memo():
    """前回の自分が残したメモ（_memo）。SDK の current() から（共有の
    プラグインサービスでも単独の起動でも）。SDK が無ければ環境変数から。"""
    try:
        from mywant import current
        return dict(current().memo or {})
    except Exception:
        try:
            return json.loads(os.environ.get("MYWANT_WANT_MEMO") or "{}") or {}
        except ValueError:
            return {}


def opens_soon(view, told):
    """発売が近いと言うか。返り値は (今言うか, 言い終えた発売の時刻)。
    同じ発売（opens_at）には一度だけ。見張りがその時に見て、まだ発売前
    （残りがある）と確かめた上で言う。"""
    opens_at = view.get("opens_at") or ""
    left = view.get("seconds_to_open") or 0
    if opens_at and 0 < left <= OPENS_SOON_SECONDS and told != opens_at:
        return True, opens_at
    return False, told


def main():
    args = parse_args(sys.argv[1:])
    now = datetime.datetime.now(datetime.timezone.utc)

    event_id = str(args.get("event_id", "")).strip()
    if event_id:
        report_progress(30, f"Checking {event_id}")
        event = get_event(event_id)
    else:
        report_progress(20, f"Searching event: {args.get('event')}")
        event = find_event_id(args)
        report_progress(60, f"Found {event.get('name', '')}")

    view = build_view(event, args, now)
    say, told = opens_soon(view, memo().get("opens_soon_told") or "")
    if say:
        emit({"_timing": "opens_soon"})
    emit({"_memo": {"opens_soon_told": told}})
    report_progress(100, view["summary"])
    emit(view)


if __name__ == "__main__":
    main()
