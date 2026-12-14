# The Oz novels by L. Frank Baum

`oz.zip` contains the narrative chapters of Baum’s fourteen Oz novels. [Project Gutenberg](https://www.gutenberg.org/ebooks/author/42) supplied the UTF-8 transcriptions and lists these editions as public domain in the United States. Check local copyright rules elsewhere. The novels are separate from Myrmia’s software license. See the [source library’s terms](https://www.gutenberg.org/policy/license.html).

| Book | Edition | Source ID | Chapters |
| ---: | --- | ---: | ---: |
| 1 | [The Wonderful Wizard of Oz](https://www.gutenberg.org/ebooks/55) | 55 | 24 |
| 2 | [The Marvelous Land of Oz](https://www.gutenberg.org/ebooks/54) | 54 | 24 |
| 3 | [Ozma of Oz](https://www.gutenberg.org/ebooks/486) | 486 | 21 |
| 4 | [Dorothy and the Wizard in Oz](https://www.gutenberg.org/ebooks/420) | 420 | 20 |
| 5 | [The Road to Oz](https://www.gutenberg.org/ebooks/485) | 485 | 24 |
| 6 | [The Emerald City of Oz](https://www.gutenberg.org/ebooks/517) | 517 | 30 |
| 7 | [The Patchwork Girl of Oz](https://www.gutenberg.org/ebooks/955) | 955 | 28 |
| 8 | [Tik-Tok of Oz](https://www.gutenberg.org/ebooks/956) | 956 | 25 |
| 9 | [The Scarecrow of Oz](https://www.gutenberg.org/ebooks/957) | 957 | 24 |
| 10 | [Rinkitink in Oz](https://www.gutenberg.org/ebooks/958) | 958 | 24 |
| 11 | [The Lost Princess of Oz](https://www.gutenberg.org/ebooks/959) | 959 | 26 |
| 12 | [The Tin Woodman of Oz](https://www.gutenberg.org/ebooks/960) | 960 | 24 |
| 13 | [The Magic of Oz](https://www.gutenberg.org/ebooks/419) | 419 | 23 |
| 14 | [Glinda of Oz](https://www.gutenberg.org/ebooks/961) | 961 | 24 |

## Rebuild the archive

From each linked edition, save **Plain Text** as `pg<ID>.txt` in the same local directory, for example `pg55.txt`. From the repository root, run `python examples/oz/prepare.py /path/to/texts`. The offline tutorial and the documentation build read the bundled archive and never download the books.

The script extracts each story from its first chapter to the end, excluding front matter, catalogs, license text and illustration placeholders. It standardizes chapter numbers, retains chapter titles, joins wrapped lines and normalizes whitespace within paragraphs. The source IDs identify editions. Transcriptions may change over time. Byte ranges in Myrmia refer to the normalized UTF-8 files in this archive.
