---
name: mywant-event-ticket-plugin
description: Ticketmaster Discovery API で催しの受付状態（発売前・先行受付中・発売中・受付終了・中止/延期）と発売開始時刻・会場・価格帯を取得してJSONで返す。チケットの発売開始を見張りたいとき、催しの会場や開演時刻を知りたいときに使用する。購入は行わない。Python標準ライブラリのみで動作する。
compatibility:
  python: ">=3.10"
  requires:
    - standard library only (urllib, json, datetime)
    - environment variable TICKETMASTER_API_KEY
metadata:
  json-schema: see "出力JSON形式" section below
---

## 使い方

```bash
python3 "${CLAUDE_SKILL_DIR}/main.py" '<JSON>'
```

例:
```bash
# 名前から探して見張る
python3 main.py '{"event":"Tokyo Jazz Festival","country":"JP"}'

# IDが分かっているものを直に引く（2回目以降はこちらが速い）
python3 main.py '{"event":"Radiohead","event_id":"K8vZ917Gku7"}'
```

引数JSONのキー:

| キー | 必須 | 意味 |
|---|---|---|
| `event` | ○（`event_id` があれば省略可） | 催しの名前。検索語にもなる |
| `event_id` | | Ticketmaster のイベントID。あれば検索を飛ばす |
| `country` | | 検索時の国コード（ISO 3166、例 `JP` `US`） |
| `keyword` | | 検索語を `event` と変えたいときだけ |

APIキーは環境変数 `TICKETMASTER_API_KEY` から読む。引数にもログにも出さない。
キーは https://developer.ticketmaster.com/ で取得できる（無料）。

## 受付の段階

| `sale_state` | 意味 |
|---|---|
| `announced` | 発売前（発売開始時刻は分かっている） |
| `presale` | 先行受付中 |
| `on_sale` | 発売中 |
| `closed` | 受付終了 |
| `canceled` / `postponed` / `rescheduled` | 中止 / 延期 / 日程変更 |
| `unknown` | 判断がつかない |

Discovery API は残席を返さない。したがって「残りわずか」「完売」は**出さない** —
言えないことは言わない。完売は `closed` に畳まれる。

## 出力JSON形式

```json
{
  "event": "Tokyo Jazz Festival",
  "event_id": "K8vZ917Gku7",
  "event_name": "TOKYO JAZZ FESTIVAL 2026",
  "sale_state": "announced",
  "sale_state_text": "発売前",
  "opens_at": "2026-09-01T10:00:00+09:00",
  "closes_at": "2026-10-02T23:59:00+09:00",
  "starts_at": "2026-10-03T19:00:00+09:00",
  "local_date": "2026-10-03",
  "local_time": "19:00:00",
  "venue": "Tokyo International Forum",
  "city": "Tokyo",
  "price_min": 8500,
  "price_max": 15000,
  "currency": "JPY",
  "ticket_url": "https://www.ticketmaster.com/event/...",
  "image_url": "https://s1.ticketm.net/dam/a/...jpg",
  "seconds_to_open": 1234,
  "poll_seconds": 3600,
  "summary": "発売前（あと20分） — Tokyo International Forum / 2026-10-03 19:00",
  "error": ""
}
```

`poll_seconds` は次の確認までの秒数で、発売が近づくほど自分で縮む
（平時 3600 → 2時間前 300 → 15分前 15）。

## 買わないこと

このスキルは受付状態を読むだけで、購入・ログイン・決済は一切行わない。
`ticket_url` を人に手渡すところまでが仕事。
