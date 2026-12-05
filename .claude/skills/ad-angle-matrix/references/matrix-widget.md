# Rendering the matrix (visualizer build spec)

Build the matrix with the `show_widget` visualizer tool, HTML mode. Adapt the template below for the specific offer and the drives the user picked.

## Rules for adapting

- **Rows** = only the drives the user selected (not always all 8). One row per drive.
- **Columns** = always the five awareness stages, left (cold) to right (warm): Unaware, Problem-aware, Solution-aware, Product-aware, Most-aware. Keep the header hints.
- **Header tint encodes temperature** and stays fixed: cold columns (unaware, problem-aware) blue `#E6F1FB`, middle (solution-aware) gray `#F1EFE8`, warm columns (product-aware, most-aware) coral `#FAECE7`. Header text uses the dark stop of each family (blue `#042C53`/`#0C447C`, gray `#2C2C2A`/`#444441`, coral `#4A1B0C`/`#712B13`).
- **Each cell** = one short angle fragment for this offer (~3–8 words). See SKILL.md "Writing the cells."
- **Row labels** are clickable. Each `onclick` calls `sendPrompt` to expand that drive into full copy across all five stages, naming the specific offer.
- **Row label text** = the drive name plus a tiny niche/product tag in the muted line.
- Keep the `sr-only` summary at the top and update it for the offer.
- All fonts stay at or above 11px. Don't change the grid CSS.

## Template

Replace the `sr-only` summary, the eight row blocks (use only the selected drives), the niche tags, and all cell fragments. Keep the style block and header row as-is.

```html
<h2 class="sr-only">A matrix of ad angles for [OFFER]: selected Life-Force desires down the side, the five stages of market awareness across the top, cold audiences on the left to warm on the right, with an example angle in every cell.</h2>
<style>
.m{display:grid;grid-template-columns:100px repeat(5,1fr);border:0.5px solid var(--color-border-tertiary);border-radius:var(--border-radius-lg);overflow:hidden;margin:0.5rem 0;}
.m>div{padding:8px 9px;border-right:0.5px solid var(--color-border-tertiary);border-bottom:0.5px solid var(--color-border-tertiary);font-size:11.5px;line-height:1.35;color:var(--color-text-primary);}
.m .hn{font-weight:500;font-size:12px;display:block;}
.m .hh{font-size:11px;display:block;margin-top:2px;}
.m .rl{cursor:pointer;background:var(--color-background-secondary);}
.m .rl:hover{background:var(--color-background-tertiary);}
.m .rn{font-weight:500;display:block;}
.m .rx{font-size:11px;color:var(--color-text-secondary);display:block;margin-top:2px;}
</style>
<div class="m">
<div style="background:var(--color-background-secondary);font-size:11px;color:var(--color-text-secondary);">drive ↓ · stage →</div>
<div style="background:#E6F1FB;"><span class="hn" style="color:#042C53;">Unaware</span><span class="hh" style="color:#0C447C;">story, raw desire</span></div>
<div style="background:#E6F1FB;"><span class="hn" style="color:#042C53;">Problem-aware</span><span class="hh" style="color:#0C447C;">name the pain</span></div>
<div style="background:#F1EFE8;"><span class="hn" style="color:#2C2C2A;">Solution-aware</span><span class="hh" style="color:#444441;">beat alternatives</span></div>
<div style="background:#FAECE7;"><span class="hn" style="color:#4A1B0C;">Product-aware</span><span class="hh" style="color:#712B13;">proof, objections</span></div>
<div style="background:#FAECE7;"><span class="hn" style="color:#4A1B0C;">Most-aware</span><span class="hh" style="color:#712B13;">price, deadline</span></div>

<div class="rl" onclick="sendPrompt('Write full ad copy across all 5 awareness stages for the [DRIVE] angle of [OFFER].')"><span class="rn">[Drive name]</span><span class="rx">[niche tag]</span></div>
<div>[unaware angle]</div>
<div>[problem-aware angle]</div>
<div>[solution-aware angle]</div>
<div>[product-aware angle]</div>
<div>[most-aware angle]</div>

</div>
```

Repeat the six-`div` row block once per selected drive (one row label + five cells). If the visualizer is unavailable, output the same content as a markdown table in the response instead.
