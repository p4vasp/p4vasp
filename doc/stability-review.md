# Stability checks for p4vasp 1.x

Run these checks from the checkout with a freshly built native extension for the active Python. Follow the [installation guide](../install/install.md) and [GTK3 test guide](GTK3-migration.md). Use a temporary home directory and copies of scientific inputs. Keep the original calculation files unchanged.

## Review procedure

1. Reproduce each reported error on the previous version. Reduce it to a short test with a known answer. Run the test before and after the change.
2. Check physical coordinates, units and mode separately. For [POSCAR](https://vasp.at/wiki/POSCAR), use a skew cell with unequal scale factors and both Direct and Cartesian input. Check the normalized cell and positions against an independent reader such as ASE. Repeat normalization and verify that the result stays the same.
3. Compare complete and interrupted calculations. Include a stale scheduler log, missing rows, invalid numeric fields and an open electronic step. Check [EDIFFG](https://vasp.at/wiki/EDIFFG) and [NELM](https://vasp.at/wiki/NELM) separately. The raw maximum includes fixed atoms. For constrained systems inspect the active degrees of freedom before interpreting it.
4. Compare each reference file with its own previous results. Check species, energies, Fermi level, forces and DOS arrays. Measure peak Python allocations separately from elapsed time. Use the same interpreter, files and machine for both revisions.
5. Run the app checks offscreen, inspect standard error through shutdown, then validate the packaged application separately on its target OS.

## Focused regression commands

Set PYTHONPATH to include lib and test, and P4VASP_HOME to the checkout. In the application environment run

```sh
python -m unittest testAtomMovement testStructure testChatContext
python -m unittest testAIRunCheck testAnalysisTools testUpdateCheck testAboutCredits
```

In the scientific environment with ASE and pymatgen run

```sh
python -m unittest testDosAnalysis testDosReplay testThermoReplay
```

For the four GTK checks run each script separately in the application environment using an offscreen backend or isolated desktop.

```sh
python test/testAiGuideGtk.py
python test/testLocalDosGtk.py
python test/testStructureStylesGtk.py
python test/testWelcomeGtk.py
```

Record failures, skips, platform, interpreter, build source and package checks independently. A parser test cannot establish the physical accuracy of a calculation.

## Review references

The coding checklist draws on [Superpowers](https://github.com/obra/superpowers/tree/522986dabe61efd8bee711a6ffe30df679cf6195/skills) for systematic debugging, test-driven development, receiving code review and verification before completion. [VASP Workflows](https://github.com/chatmaterials/vasp-workflows/tree/abfe927fb4913c0caf464cd2946fda33b0622444) and [VASP Analysis](https://github.com/chatmaterials/vasp-analysis/tree/62c35fb2b56b66c7a931bb74a1bc4096d7fc701f) informed the input and output checks. These are optional review resources. Running p4vasp and its tests does not require installing them.
