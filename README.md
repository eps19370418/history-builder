# History Builder

Align events with daily observations and extract reproducible time windows in Python. History Builder keeps the original event date alongside the date you actually observe. It works with trading sessions, sensor readings or any other daily series with gaps.

**Python 3.10+ · Standard library · MIT**
[日本語](#日本語) · [Contributing](CONTRIBUTING.md)

## A weekend example

A Saturday announcement falls between Friday and Monday observations. Which row should anchor the analysis? Choose a policy and keep the decision visible in the result.

Clone this repository and run the following from its root. For a notebook, place `history_builder.py` alongside it.

```python
from history_builder import Calendar

days = ["2024-08-01", "2024-08-02", "2024-08-05", "2024-08-06"]
calendar = Calendar(days)
window = calendar.window("2024-08-03", before=1, after=1, policy="next")
assert window["event_date"] == "2024-08-03"
assert window["anchor"] == "2024-08-05"
assert days[window["left"]:window["stop"]] == [
    "2024-08-02", "2024-08-05", "2024-08-06"
]
```

| Policy | Missing date within coverage |
| --- | --- |
| `next` (default) | First observation after the event |
| `previous` | Last observation before the event |
| `exact` | Return `None` |

All policies use the event date when present and return `None` outside the series. A gap may reflect missing data or a closure. The library makes no exchange-calendar assumptions. For forecasting, exclude observations unavailable at the decision time.

- Supply strictly increasing, unique ISO dates, Python dates or datetimes. Convert to local market time first. Datetimes retain their displayed calendar date.
- `before` and `after` count rows on either side of the anchor (30 each by default). At a boundary, `clipped` is true and the returned counts reflect available rows.
- `start` and `end` are inclusive dates. The anchor position is `index`. Use zero-based `left:stop` for slicing, including with pandas `iloc`.

## CSV and plots

```python
from history_builder import Calendar, read_events, series

events = read_events("date,name,category\n2024-08-03,Announcement,Demo")
rows = series("Date,Close\n2024-08-05,103\n2024-08-02,101")
cal = Calendar(d for d, value in rows)
assert cal.window(events[0]["date"], policy="previous")["anchor"] == "2024-08-02"
```

Use `load_events(path)` for a UTF-8 CSV with required fields `date,name` and optional `category,source,note`. Use YYYY-MM-DD. For observations, `series(text)` accepts date and value, price or close (case insensitive), also reads US MM/DD/YYYY and sorts rows by date. It rejects duplicate dates and non-finite values. With an existing Matplotlib date axis, call `mark_event(ax, window)` for a matched window.

## Contributing

Pull requests and issues are welcome. Run `python -m unittest -v` locally. Small synthetic examples are especially helpful for edge cases. See [the contribution guide](CONTRIBUTING.md) and [MIT license](LICENSE).

## 日本語

History Builder は、イベント発生日と実際の観測日を分けて記録し、前後のデータを取り出す Python モジュールです。株価に限らず、観測のない日を含む日次データに使えます。

上の例では土曜日の発表に対して、次の観測日なら月曜日、前の観測日なら金曜日を基準にします。当日限定では該当なしとなります。収録期間外のイベントはすべて対象外です。前後の幅は観測件数で指定します。

このリポジトリには共通機能とテストを収録しています。追加のライブラリなしで試せます。改善提案やプルリクエストは日本語でも歓迎します。
