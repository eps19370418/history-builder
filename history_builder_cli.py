"""Register and select events in a History Builder CSV."""
import argparse
import csv
import json
import sys

from history_builder import event_choices, load_events, register_event, select_events, write_events


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)

    add = commands.add_parser('add', help='register an event or create a new CSV')
    add.add_argument('csv')
    add.add_argument('date')
    add.add_argument('name')
    add.add_argument('--source')
    add.add_argument('--note')

    select = commands.add_parser('select', help='write matching events as CSV')
    select.add_argument('csv')

    for command in (add, select):
        command.add_argument('--major', action='store_true', help='historically significant event')
        command.add_argument('--country')
        command.add_argument('--market')
        command.add_argument('--category')

    choices = commands.add_parser('choices', help='list available country, market and category labels')
    choices.add_argument('csv')

    args = parser.parse_args(argv)
    try:
        if args.command == 'add':
            fields = ('date', 'name', 'source', 'note', 'country', 'market', 'category')
            row = {field: getattr(args, field) for field in fields}
            if args.major:
                row['major'] = 'yes'
            added = register_event(args.csv, row)
            print('Event registered.' if added else 'Event already registered.')
            return

        rows = load_events(args.csv)
        if args.command == 'choices':
            print(json.dumps(event_choices(rows), ensure_ascii=False, indent=2))
        else:
            matches = select_events(rows, major=args.major, country=args.country,
                                    market=args.market, category=args.category)
            write_events(sys.stdout, matches)
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
