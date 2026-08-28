# Chess position extraction prompt

You will be shown a rendered chess board. The bar above the board states
whose turn it is. White pieces are light with a dark outline; black pieces
are dark. Extract the complete position. Read the image carefully - do not
assume standard layouts, and do not copy any example values: they are
examples of FORMAT only, not of this position.

Respond with the following fields, one per line, plain text:

## Turn
- turn: white (or black - whoever is to move, as stated on the top bar)

## Occupied squares
- One line per occupied square, "<square>: <piece>", e.g. "e4: white-pawn".
- Squares in algebraic notation, files a-h, ranks 1-8 (rank 1 at the bottom).
- Pieces as "<color>-<type>": white-pawn, white-knight, white-bishop,
  white-rook, white-queen, white-king, black-pawn, black-knight,
  black-bishop, black-rook, black-queen, black-king.

## Kings
- white king square: <square>
- black king square: <square>

## Counts
- white piece count: <number of white pieces including pawns and king>
- black piece count: <number of black pieces including pawns and king>
- white pawn count: <number of white pawns>
- black pawn count: <number of black pawns>

## Rank 1
- rank 1 pieces: <comma-separated piece tokens on rank 1, or "none">

## a-file
- a-file count: <number of occupied squares on the a-file>

Example format only (NOT this position) - a full extracted answer for the
standard starting position, so you can see the exact shape of every line:

turn: white
occupied squares:
a1: white-rook
b1: white-knight
c1: white-bishop
d1: white-queen
e1: white-king
f1: white-bishop
g1: white-knight
h1: white-rook
a2: white-pawn
b2: white-pawn
c2: white-pawn
d2: white-pawn
e2: white-pawn
f2: white-pawn
g2: white-pawn
h2: white-pawn
a7: black-pawn
b7: black-pawn
c7: black-pawn
d7: black-pawn
e7: black-pawn
f7: black-pawn
g7: black-pawn
h7: black-pawn
a8: black-rook
b8: black-knight
c8: black-bishop
d8: black-queen
e8: black-king
f8: black-bishop
g8: black-knight
h8: black-rook
white king square: e1
black king square: e8
white piece count: 16
black piece count: 16
white pawn count: 8
black pawn count: 8
rank 1 pieces: white-rook, white-knight, white-bishop, white-queen, white-king, white-bishop, white-knight, white-rook
a-file count: 2

This example is the memorized starting position - the actual image shows a
different, generated position with a different number of pieces. Transcribe
what you SEE, not what you know about chess openings.
