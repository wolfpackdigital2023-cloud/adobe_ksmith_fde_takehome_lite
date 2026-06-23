# Context: aquapure_water

This folder's filenames don't slug-match any single brief product (the
folder is one brand/asset-line shared across multiple SKUs, named for
neither). This table maps each brief product's slug to which container
variant in this folder it should use. `stages/generate` reads this file
before falling back to exact-folder-slug matching — see skill
`product-asset-resolution.md`.

Cell values for `blank` / `master_psd` are filenames relative to this
folder.

## Product mapping

| product_slug | variant | blank | master_psd |
|---|---|---|---|
| aquapure-750ml-glass-bottle | bottle | aquapure_water_bottle_vertical_blank.png | aquapure_water_bottle_vertical_master.psd |
| aquapure-desk-edition | can | aquapure_water_can_blank_label.png | aquapure_water_can_master.psd |
| aquapure-still-mineral-water | can | aquapure_water_can_blank_label.png | aquapure_water_can_master.psd |

## Not mapped

- `aquapure-bottle-and-carrier-system` — a multi-item shot (tote bag +
  bottle); neither the single-bottle nor single-can blank/master matches
  it. Falls back to full AI hero generation, same as a product with no
  asset folder at all.

## Logos
Always pull logos from the logos folder. Pick between those that are available and approved. 