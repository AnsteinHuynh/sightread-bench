# Mahjong state extraction prompt (adapted from the original benchmark prompt)

You will be shown a screenshot of an online riichi mahjong game (MahjongSoul).
Extract the complete game state. Read the image carefully - do not assume
standard layouts, and do not copy any example values: they are examples of
FORMAT only, not of this game.

Respond with the following fields:

## Seats (wind + points, clockwise from bottom)
- Me myself (bottom): wind, points
- Person to the right: wind, points
- Person to the left: wind, points
- Person to the top (across): wind, points

## Dora
- Dora indicator (the tile in the top-left dora box): <tile>
- Dora value (the tile the indicator points to): <tile>

## Round
- Round count: <wind> <1-4>, <N> tiles left

## Room information
- "<room / rank text shown in the lobby bar>"

## Hand (your 14 tiles, space-separated)
- Hand: <tiles>

## Discard rivers (chronological order, left to right, top to bottom per pond)
- Person to the right: <tiles or "no tiles">
- Person to the left: <tiles or "no tiles">
- Person to the top: <tiles or "no tiles">

## Calls (pon/chii/kan declared by each seat, with tiles)
- Me myself: <pon/chii/kan + tiles, or "none">
- Person to the right: <...>
- Person to the left: <...>
- Person to the top: <...>

Tile notation: digits + suit letter (m=characters, p=circles, s=bamboo),
e.g. 1m 5p 7s. Red fives: write 0m / 0p / 0s. Winds: east/south/west/north.
Dragons: red dragon = R, white dragon = W, green dragon = G.

Example format only (NOT this game): Hand: 1m 2m 3m 1p 2p 3p 1s 2s 3s north
south west north R
