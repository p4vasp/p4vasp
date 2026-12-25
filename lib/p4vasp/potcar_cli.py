"""Headless POTCAR library selection and assembly for p4v pp and p4v potcar."""
import argparse
from pathlib import Path
import sys
from p4vasp.cli_json import emit
from p4vasp.potcar import (settings, choose_library, poscar_species, plan, write_potcar,
                           library_label, check_name, save_preferences, potentials, preferred, overrides_for)
from p4vasp.resource_data import ResourceStore


def set_library(store, config, requested, as_json):
    library = choose_library(config, requested, allow_repository=True)
    save_preferences(store, library)
    if as_json:
        emit('potcar', dict(library=str(library)), files=(store.path('potcar'),))
    else:
        print('Saved default POTCAR library: ' + str(library))
    return 0


def manage_defaults(store, config, library, options):
    wiki = config['recommendation']['standard']
    if options.default:
        choices = {}
        for name in options.default:
            symbol = check_name(name)
            if symbol in choices:
                raise ValueError('Specify only one potential for ' + symbol)
            choices[symbol] = name
        save_preferences(store, library, choices, remember=False)
        if options.json:
            emit('potcar', dict(library=str(library), selected=choices), files=(store.path('potcar'),))
        else:
            for symbol, name in choices.items():
                print(f"{symbol}: {name}" + (" (VASP Wiki)" if name == wiki.get(symbol) else ""))
        return 0

    available = potentials(library)
    if options.list is not None:
        symbol = options.list
        if check_name(symbol) != symbol:
            raise ValueError('Use an element symbol, e.g. --list Cu.')
        selected = preferred(config, library, symbol)
        names = [name for name in available if name.startswith(symbol) and check_name(name) == symbol]
        if not names:
            raise ValueError('No potentials found for ' + symbol)
        if options.json:
            emit('potcar', dict(library=str(library), symbol=symbol, potentials=names,
                                selected=selected, wiki=wiki.get(symbol)))
        else:
            for name in names:
                print(('* ' if name == selected else '  ') + name +
                      (' (VASP Wiki)' if name == wiki.get(symbol) else ''))
            if selected not in names:
                print('Default unavailable: ' + (selected or 'none'))
        return 0

    rows = [dict(symbol=symbol, name=name, wiki=wiki.get(symbol), available=name in available)
            for symbol, name in sorted(overrides_for(config, library).items())]
    if options.json:
        emit('potcar', dict(library=str(library), defaults=rows))
    else:
        print('Element  Default  VASP Wiki' if rows else 'No custom defaults for this library.')
        for row in rows:
            print(row['symbol'], row['name'], (row['wiki'] or '-') + ('' if row['available'] else ' (missing)'))
    return 0


def main(args=None):
    parser = argparse.ArgumentParser(
        prog='p4v potcar', description='Set the default POTCAR library or assemble potentials in POSCAR species order.')
    parser.add_argument('elements', nargs='*', help='e.g. Cu O, or explicit Cu_pv O; otherwise read POSCAR')
    parser.add_argument('--poscar', help='input structure (default: POSCAR)')
    parser.add_argument('--library', metavar='PATH', help=(
        'Use alone to save the default library without generating POTCAR. With other actions, elements, '
        '--poscar, --output or --force, select the library for this run only.'))
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--default', nargs='+', metavar='NAME', help='Save exact folder names, e.g. Cu O_h. Choose the Wiki name to reset.')
    action.add_argument('--defaults', action='store_true', help='Show custom choices alongside VASP Wiki recommendations.')
    action.add_argument('--list', metavar='ELEMENT', help='List variants and mark the active choice with *.')
    parser.add_argument('-o', '--output', help='output file (default: POTCAR)')
    parser.add_argument('--force', action='store_true', help='explicitly replace an existing output')
    parser.add_argument('--json', action='store_true', help='print one JSON object (schema p4vasp-cli/1) instead of text')
    options = parser.parse_args(args)
    try:
        store = ResourceStore()
        config = settings(store)
        if options.library is not None and not options.library.strip():
            raise ValueError('Specify a non-empty POTCAR library path.')
        generate = options.elements or options.poscar is not None or options.output is not None or options.force
        manage = options.default or options.defaults or options.list is not None
        if manage and generate:
            raise ValueError('Run potential selection separately from POTCAR generation.')
        if options.library and not generate and not manage:
            return set_library(store, config, options.library, options.json)
        library = choose_library(config, options.library)
        if manage:
            return manage_defaults(store, config, library, options)
        if options.poscar is None:
            options.poscar = 'POSCAR'
        if options.output is None:
            options.output = 'POTCAR'
        species = options.elements or poscar_species(options.poscar)
        overrides = {}
        for index, token in enumerate(species):
            if '=' in token:
                symbol, name = token.split('=', 1)
                if check_name(symbol) != symbol: raise ValueError('Use Element=Potential, e.g. Cu=Cu.')
                check_name(name, symbol); species[index] = symbol; overrides[index] = name
        records = plan(species, library, config, overrides)
        output = Path(options.output).expanduser().resolve()
        if output.is_relative_to(library): raise ValueError('Output must be outside the source library.')
        write_potcar(records, options.output, options.force)
    except (OSError, ValueError) as error:
        if options.json:
            emit('potcar', error=error); return 1
        print('POTCAR: '+str(error), file=sys.stderr); return 1
    if options.json:
        potentials = [dict(symbol=r['symbol'], name=r['name'], title=r['title'], functional=r['functional'],
                           zval=r['zval'], enmax_eV=r['enmax'], sha256=r['sha256']) for r in records]
        emit('potcar', dict(library=str(library), library_label=library_label(library), potentials=potentials,
                            output=str(output)), files=(output,))
        return 0
    print('Library: '+library_label(library))
    print('Order: '+' → '.join(r['name'] for r in records))
    print('Saved '+str(options.output))
    return 0
