# Metal instance uploads on 0.3

Replay the comparison on a Mac with Metal and the development dependencies.

```sh
./scripts/replay-metal target/metal-uploads --uploads-only
```

The [M2 Max run](environment.json) used macOS 27.3.1 and the GPUI build’s
224-byte quad layout. There was no window or live input. Each fixture renders
the same patterned backdrop twice. The control binds the selected quads
inline. The second render calls the patched Rust uploader with the original
positions in a 32-quad window, then binds a shared Metal buffer at a nonzero
offset. Every visible RGB sample matched across [seven scenes](uploads.json).

| Scene | Quads | Draws | Temporary bytes removed | Final buffer bytes |
| --- | ---: | ---: | ---: | ---: |
| Single | 1 | 1 | 0 | 224 |
| Full window | 32 | 1 | 7,168 | 7,168 |
| Across windows | 40 | 2 | 8,960 | 8,960 |
| Sparse selections | 24 | 8 | 5,376 | 5,376 |
| Text between lenses | 24 | 24 | 0 | 5,376 |

The byte counts follow from the recorded masks and quad size. Previously,
each pass with two or more quads cloned its selections into a vector before
copying them to the instance buffer. The renderer now copies each contiguous
run directly. Inline draws here serve as a pixel reference only. These counts
do not measure driver traffic, GPU time or frame delivery.
