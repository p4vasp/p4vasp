"""Headless POTCAR library selection and assembly for p4v pp and p4v potcar."""
import argparse
from pathlib import Path
import sys
from p4vasp.cli_json import emit
from p4vasp.potcar import (settings, choose_library, poscar_species, plan, write_potcar,
                           library_label, check_name, save_preferences)
from p4vasp.resource_data import ResourceStore


def set_library(store, config, requested, as_json):
    library = choose_library(config, requested, allow_repository=True)
    save_preferences(store, library)
    if as_json:
        emit('potcar', dict(library=str(library)), files=(store.path('potcar'),))
    else:
        print('Saved default POTCAR library: ' + str(library))
    return 0


def main(args=None):
    parser = argparse.ArgumentParser(
        prog='p4v potcar', description='Set the default POTCAR library or assemble potentials in POSCAR species order.')
    parser.add_argument('elements', nargs='*', help='e.g. Cu O, or explicit Cu_pv O; otherwise read POSCAR')
    parser.add_argument('--poscar', help='input structure (default: POSCAR)')
    parser.add_argument('--library', metavar='PATH', help=(
        'Use alone to save the default library without generating POTCAR. With elements, '
        '--poscar, --output or --force, select the library for this run only.'))
    parser.add_argument('-o', '--output', help='output file (default: POTCAR)')
    parser.add_argument('--force', action='store_true', help='explicitly replace an existing output')
    parser.add_argument('--json', action='store_true', help='print one JSON object (schema p4vasp-cli/1) instead of text')
    options = parser.parse_args(args)
    try:
        store = ResourceStore()
        config = settings(store)
        if options.library is not None:
            if not options.library.strip():
                raise ValueError('Specify a non-empty POTCAR library path.')
            if not options.elements and options.poscar is None and options.output is None and not options.force:
                return set_library(store, config, options.library, options.json)
        library = choose_library(config, options.library)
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
