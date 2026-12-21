# v3 (2026-12-21)

* more minimal low slots (bass from 1 note, drums from 2 hits)
* odd-length banks (1x, ex) and cross-rhythm banks (6x, cx)
* arrangement: 28 four-row song sections, each followed by two single-row
  polyrhythm loops (3:4, 4:5, 5:6, 7:8, 3:4:5 ...)
* echo and drive off in 224 of 256 projects; basses centred, toms audible
* project 88: the Amen break plus 250 variations

Reproduce (from the repository root):

```sh
python3 versions/v3/generate.py out-v3 --template templates/base.sav
python3 versions/v3/validate.py out-v3/conf
(cd out-v3/conf && sha256sum -c ../../versions/v3/SHA256SUMS)
```

Ready-made files are attached to the GitHub release `v3`.
