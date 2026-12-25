# Real photos (tried on Dec 24, 3:20 AM)
No photo is kept here: they belong to others. These public repositories hold them, all test pictures for document scanners or drawings:
- First set, 67 pictures, looked at while changing photo.js: spmallick/learnopencv (Automatic-Document-Scanner/inputs), andrewdcampbell/OpenCV-Document-Scanner, puffinsoft/jscanify, vipul-sharma20/document-scanner, murtazahassan/Document-Scanner, mzucker/noteshrink, Breta01/handwriting-ocr, facebookresearch/AnimatedDrawings (four real drawings of characters).
- Fresh set, 73 pictures, fetched after the change was final and run once for old and new: phminh151, ouassim-behlil, filipkonopacki, abhiwalia15, 0AliPrs0 (ten empty tables among them) and other small scanner repositories.

`find_real.js PHOTO.js OUT.json` runs the finder over /home/user/rt/list.json: [name, width, height, source] with NAME.raw as RGBA bytes, longest side 1800. Every result was drawn on contact sheets and judged by eye.

| | before | after |
| --- | --- | --- |
| First set: whole flat sheets with four corners in view | 33 of 47 | 43 of 47 |
| Fresh set: the same | 28 of 34 | 31 of 34 |
| Fresh set: crumpled till receipts | 4 of 20 | 7 of 20 |
| A sheet claimed on ten empty tables | 0 | 0 |
| Wrong corners, both sets | 0 | 1 (a graph pad's margin taken for its edge) |

Sketchbook spreads (4:17 AM run): 21 of the pictures above run again with findSheets: no single sheet is taken for two, and the corners look right by eye. Two of the public book-scanning repositories (jglev/voussoir, ytsutano/bookscan) hold the same photo of an open book, the only real spread found; its curled pages aren't found by themselves. Wikimedia and Openverse can't be reached from here.
