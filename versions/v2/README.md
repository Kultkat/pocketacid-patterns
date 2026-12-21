# v2 (2026-12-20)

The second generation of projects:

* 255 bass + 255 drum patterns per project, every pattern 16 steps long
* density rises linearly with the slot number (bass 3 to 16 notes, drums 5 to 75 hits)
* 16 styles per project, one per row of 16 slots
* arrangement: 51 four-row song sections, the 4th row of each is a drum fill
* the template's echo and mixer settings were used as they were (both basses
  sent about 60% to a long echo and were panned hard left)

Reproduce (from the repository root):

```sh
python3 versions/v2/generate.py templates/base.sav out-v2 --projects 0-255
(cd out-v2/conf && sha256sum -c ../../versions/v2/SHA256SUMS)
```

Ready-made files are attached to the GitHub release `v2`.
