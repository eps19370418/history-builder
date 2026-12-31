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

## Reuse an alignment

`locate()` returns the matched row index. Use it to build windows of different sizes from one alignment. `window_at()` also accepts `None` from an unmatched lookup and returns `None`.

```python
anchor = calendar.locate("2024-08-03")
short = calendar.window_at(anchor, before=1, after=0, event_date="2024-08-03")
long = calendar.window_at(anchor, before=2, after=1, event_date="2024-08-03")
```

If you have actual observation times, `locate_after()` finds the first observation strictly after a timestamp. An event at the exact observation time advances to the next row.

```python
closes = [f"{d}T15:00:00+09:00" for d in days]
timed_calendar = Calendar(days, observed_at=closes)
anchor = timed_calendar.locate_after("2024-08-02T06:00:00Z")
assert timed_calendar.days[anchor] == "2024-08-05"
```

Supply one timestamp per local observation date, with an explicit UTC offset. `Calendar.observed_at` holds the timestamps in UTC, in the same order as `Calendar.days`. Use the calendar for the actual observations your analysis needs, including any changes to session hours.

## CSV and plots

```python
from history_builder import Calendar, read_events, series

events = read_events("date,name,category\n2024-08-03,Announcement,Demo")
rows = series("Date,Close\n2024-08-05,103\n2024-08-02,101")
cal = Calendar(d for d, value in rows)
assert cal.window(events[0]["date"], policy="previous")["anchor"] == "2024-08-02"
```

Use `load_events(path)` for a UTF-8 CSV with required fields `date,name` and optional `category,source,note,major,country,market`. Use YYYY-MM-DD. For observations, `series(text)` accepts date and value, price or close (case insensitive), also reads US MM/DD/YYYY and sorts rows by date. It rejects duplicate dates and non-finite values. With an existing Matplotlib date axis, call `mark_event(ax, window)` for a matched window.

## Register and select events

Use `major=yes` for events you consider historically significant. Add country or region labels in `country`, and an exchange or index label in `market`. Use `category` for the kind of event, such as `Index rebalance`. An event can use any combination of these fields. Separate multiple country or market labels with `|` (for example, `JP|US`). A blank field leaves that classification unspecified.

From the repository root, try these commands with the synthetic events below. The `add` command creates the CSV if needed. The `select` command writes CSV to standard output, so you can save a selection as a file.

```sh
python -m history_builder_cli add demo-events.csv 2024-01-04 'Example major event' --major --country 'JP|US'
python -m history_builder_cli add demo-events.csv 2024-02-01 'Example index rebalance' --country JP --market 'Demo 100' --category 'Index rebalance'
python -m history_builder_cli choices demo-events.csv
python -m history_builder_cli select demo-events.csv --major --country JP
python -m history_builder_cli select demo-events.csv --market 'Demo 100' --category 'Index rebalance' > rebalances.csv
```

Filters match full labels, ignore case, and must all match. A recurring event such as an index rebalance can use one row per effective date with the same market and category labels. Use `register_event(path, row)` and `select_events(rows, ...)` for the same operations in Python. Existing event CSVs can be read and updated with these commands.

Edit an event's existing CSV row to correct its labels. The `add` command appends a row unless the same record is already present.

## Contributing

Pull requests and issues are welcome. Run `python -m unittest -v` locally. Small synthetic examples are especially helpful for edge cases. See [the contribution guide](CONTRIBUTING.md) and [MIT license](LICENSE).

## 日本語

History Builder は、イベント発生日と実際の観測日を分けて記録し、前後のデータを取り出す Python モジュールです。株価に限らず、観測のない日を含む日次データに使えます。

上の例では土曜日の発表に対して、次の観測日なら月曜日、前の観測日なら金曜日を基準にします。当日限定では該当なしとなります。収録期間外のイベントはすべて対象外です。前後の幅は観測件数で指定します。

同じ基準で異なる幅を使う場合は、`locate()` で基準行を一度取得し、`window_at()` に渡します。実際の観測時刻が分かる場合は、`locate_after()` で指定時刻より後の最初の観測行を取得できます。

イベントは重大度（`major`）、国・地域（`country`）、市場・指数（`market`）、種類（`category`）を組み合わせて登録できます。上の [登録・選択例](#register-and-select-events) のように、`choices` で登録済みの分類を確認し、`select` で「日本の重大イベント」や「この指数の定期入れ替え」だけをCSVに出せます。

登録済みのイベントの分類を訂正する場合は、CSV の該当行を編集してください。`add` は同じ内容の行がなければ新しい行を追加します。

このリポジトリには共通機能とテストを収録しています。追加のライブラリなしで試せます。改善提案やプルリクエストは日本語でも歓迎します。
