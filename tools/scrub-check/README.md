# scrub-check

Scan a folder for personal data and secrets before publishing it. Requires Python 3, with no extra packages.

```sh
python tools/scrub-check/scrub-check.py ./my-folder
python tools/scrub-check/scrub-check.py ./my-folder --private-terms ./private-terms.txt
```

The optional private terms file contains one literal term per line, such as a username or computer name. Keep it outside the folder you scan. Matches are not case-sensitive.

The output shows the file, line number, and type of match. Exit code 0 means no matches, 1 means matches were found, and 2 means an input or usage error. Binary files and `.git` folders are skipped.

To allow an intended match, add a narrow rule to `.scrubignore` in the scanned folder, for example `README.md:3:email`. Read the files yourself as well, because a pattern scan cannot catch every private detail.
