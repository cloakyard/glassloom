// Installed beside both the Metal and Direct3D 11 renderers by scripts/prepare.
// Plan in drawable pixels, independent of the device and its texture API.
#[path = "glass_sampling.rs"]
mod sampling;
pub use sampling::Lens;

const ALIGN: u32 = 1 << sampling::MAX_MIP; // GPUI samples levels 0 through 4.
const BUCKET: u32 = 64;

fn axis(extent: u32, start: f32, length: f32, pad: f32, block: u32) -> (u32, u32) {
    // Only the levels the shader reads need the same normalized texel centers.
    // Keep the 16 px grid below even on a shallow read. Every endpoint then
    // aligns to the largest power of two dividing both ALIGN and the extent,
    // so a union stays aligned for the deepest lens sharing that snapshot.
    if extent % block != 0 || !start.is_finite() || !(length > 0.) {
        return (0, extent);
    }
    // Include both neighbors of every bilinear tap at the coarsest level.
    // Reserve one extra block so fractional motion can't resize the texture.
    let margin = pad + ALIGN as f32;
    let needed = length + 2. * margin + ALIGN as f32;
    if !needed.is_finite() || needed >= extent as f32 {
        return (0, extent);
    }
    let size = ((needed.ceil() as u32).div_ceil(BUCKET) * BUCKET).min(extent);
    let origin = ((start - margin) as u32 / ALIGN * ALIGN).min(extent - size);
    (origin, size)
}

/// Return the origin and size of a mip-aligned snapshot in device pixels.
pub fn region(viewport: [u32; 2], bounds: [f32; 4], scale: f32, bend: f32, frost: f32) -> [u32; 4] {
    let pad = sampling::general_padding(scale, bend, frost, 10. * scale);
    let [left, top, width, height] = bounds;
    let (x, w) = axis(viewport[0], left, width, pad, ALIGN);
    let (y, h) = axis(viewport[1], top, height, pad, ALIGN);
    [x, y, w, h]
}

/// Only plan consecutive glass quads within a single GPUI primitive batch.
/// Limit lookahead and keep the dependency set in a single word.
pub const WINDOW: usize = u32::BITS as usize;

// Six transfer rectangles and dependency masks occupy 120 bytes instead
// of 640. Keep one compact specialization for short moving rows.
const COMPACT: usize = 6;

type Rect = [u32; 4];

#[derive(Clone, Copy, Default, PartialEq)]
struct Footprint {
    copy: Rect,
    blit: Rect,
    read: [f32; 4],
    write: [f32; 4],
    mip_levels: u32,
}

// Reserve a texel for filtering and two per finer level for downsampling.
// An odd mip dimension shifts texel centers. Keep the existing three-block
// minimum even when rounding barely changes the pitch.
fn odd_halo(extent: u32, block: u32) -> f32 {
    let pitch = extent as f32 / (extent / block) as f32;
    (3. * pitch - 2.).max(3. * block as f32)
}

impl Lens {
    #[inline(always)]
    fn footprint(self, viewport: [u32; 2], uniform_group: bool) -> Footprint {
        let [x, y, w, h] = self.bounds;
        let inward = self.inward_padding();
        let edge = self.edge();
        let write = [x - edge, y - edge, x + w + edge, y + h + edge];
        let last_mip = self.sampled_mip();
        let block = 1 << last_mip;
        let pad = inward.unwrap_or_else(|| {
            sampling::general_padding(self.scale, self.bend, self.frost, 10. * self.scale)
        });
        let copy = if self.transposed_button() {
            [0, 0, viewport[0], viewport[1]]
        } else if block == ALIGN && inward.is_none() {
            region(viewport, self.bounds, self.scale, self.bend, self.frost)
        } else {
            let (left, width) = axis(viewport[0], x, w, pad, block);
            let (top, height) = axis(viewport[1], y, h, pad, block);
            [left, top, width, height]
        };
        // Keep the original texture for identical UVs and batching. A
        // smaller bucket can split adjacent plates into extra passes.
        let flat = self.standard && last_mip == 0 && self.snapshot_padding().is_some();
        let pad = if flat {
            edge
        } else if uniform_group && self.strength == 0.5 {
            // At Regular, glass_fragment caps the bend even at joins.
            // Bound the displaced filter and outward reflection separately.
            let limit = (1.07 * self.radius / (45. * self.scale)).min(1.);
            let filtered = self.bend * limit + (1.5 * self.frost).max(4. * self.scale);
            let reflected = self.bend.min(0.70 * self.radius);
            pad.min(edge + filtered.max(reflected))
        } else {
            pad
        };
        let mut blit = copy;
        let [left, top, width, height] = copy;
        let mut read = [
            left as f32,
            top as f32,
            (left + width) as f32,
            (top + height) as f32,
        ];
        // Trim the transfer inside the allocated texture.
        if !self.transposed_button() {
            for i in 0..2 {
                let extent = viewport[i];
                let texels = extent / block;
                if texels < 16 {
                    continue;
                }
                let aligned = extent % block == 0;
                let (reach, grid) = if aligned {
                    // A texel at the coarsest level covers exactly one block
                    // of source pixels. Each bilinear tap reads floor(u - .5)
                    // and its neighbor in texel units. Round out after adding
                    // half a block plus one base pixel for coordinate error.
                    (pad + 0.5 * block as f32 + 1., block)
                } else {
                    (pad + odd_halo(extent, block), ALIGN)
                };
                let lo = self.bounds[i] - reach;
                let hi = self.bounds[i] + self.bounds[i + 2] + reach;
                // Only unaligned inward capsules have tighter read dependencies.
                if !aligned && inward.is_some() {
                    read[i] = lo;
                    read[i + 2] = hi;
                }
                if lo.is_finite() && hi.is_finite() && self.bounds[i + 2] > 0. {
                    let start = (lo as u32 / grid * grid).max(copy[i]);
                    let end = ((hi.ceil() as u32).saturating_add(grid - 1) / grid * grid)
                        .min(copy[i] + copy[i + 2]);
                    if start < end {
                        blit[i] = start;
                        blit[i + 2] = end - start;
                        // A flat face has no displaced or filtered ray. A
                        // neighboring plate can share the snapshot when it
                        // only writes into unused space in this bucket.
                        if flat {
                            read[i] = start as f32;
                            read[i + 2] = end as f32;
                        }
                    }
                }
            }
        }
        Footprint {
            copy,
            blit,
            read,
            write,
            mip_levels: last_mip + 1,
        }
    }
}

/// Classify the packed Metal material before the portable lens drops its
/// per-member diameters. Replay and the window renderer use identical tags.
pub fn metal_profile(material: &[f32; 28]) -> (Lens, bool) {
    let lens = Lens::from(material);
    let circular = circular_profile(
        lens.flags,
        material[15] as u8,
        material[14],
        material[13],
        [material[16], material[17], material[18]],
    );
    (lens, circular)
}

/// Only tag profiles whose full geometry survives conversion to Lens.
/// A single lens can use the first diameter slot for dispersion.
pub fn circular_profile(
    flags: u8,
    members: u8,
    spacing: f32,
    offset: f32,
    diameters: [f32; 3],
) -> bool {
    spacing >= 0.
        && diameters[1] == 0.
        && diameters[2] == 0.
        && match members {
            0 => false,
            1 => flags == 0 && offset == 0.,
            _ => flags <= 1 && diameters[0] == 0.,
        }
}

// At Clear the uniform group has a single ray, no secondary detail and
// no reflection texture. The radius cap in glass_fragment applies even
// across a join. At the saddle the gradient can turn in any direction,
// so bound the displacement on both axes without assuming inward travel.
fn clear_group_read(lens: Lens, footprint: &mut Footprint) -> bool {
    if lens.strength != 0. || footprint.mip_levels != 1 {
        return false;
    }
    let limit = (1.30 * lens.radius / (45. * lens.scale)).min(1.);
    // Mirror quad_vertex: each group expands by ceil(scale). Round the
    // expanded quad out once. Even a join with a long reach cannot write
    // outside this rectangle. At level zero every fragment starts at the
    // texel center. A displacement of d can touch at most ceil(d) adjacent
    // texels under bilinear filtering. Reserve half a texel for coordinate
    // error before rounding out, including for integral displacements.
    let edge = lens.scale.ceil();
    let reach = (limit * lens.bend + lens.frost + 0.5).ceil();
    for i in 0..2 {
        let start = lens.bounds[i];
        let end = start + lens.bounds[i + 2];
        let first = (start - edge).floor();
        let last = (end + edge).ceil();
        footprint.write[i] = first;
        footprint.write[i + 2] = last;
        footprint.read[i] = footprint.read[i].max(first - reach);
        footprint.read[i + 2] = footprint.read[i + 2].min(last + reach);
    }
    true
}

// Only the Metal circular-corner shader has this scheduling proof.
// Continuous corners, sheet rays and special flags must opt out before
// reducing the renderer's attributes to the portable Lens description.
#[inline(always)]
fn radial_read(lens: Lens, viewport: [u32; 2], footprint: &mut Footprint) -> bool {
    let [x, y, width, height] = lens.bounds;
    let radius = 0.5 * width;
    if !(lens.inward_padding().is_some()
        && !lens.shadow
        && width == height
        && radius >= 4.
        && lens.bend.is_finite()
        && lens.bend >= radius
        && lens.frost.is_finite()
        && lens.frost >= 0.
        && lens.scale > 0.
        && lens.scale <= 0.55 * radius
        && x >= 0.
        && x + width <= viewport[0] as f32
        && y >= 0.
        && y + height <= viewport[1] as f32)
    {
        return false;
    }

    // In glass_fragment at Regular strength the edge ray bends by a
    // full radius. At normalized depth t in [0,1] the radial distance
    // after refraction is r * (sqrt(t*(2-t)) - .55*t). Its maximum is
    // r * (sqrt(1+.55^2)-.55) < .60*r. Deeper pixels stay within .45*r.
    // A circle has no shoulder shift. Detail reads the center ray and
    // dispersion reweights the same 3x3 frost taps.
    let block = 1 << (footprint.mip_levels - 1);
    let span = 0.60 * radius + lens.frost;
    // Match quad_vertex: without a keyline or shadow Metal rasterizes
    // exactly the outward-rounded rectangle. An integral edge never
    // writes into the next texel, even when the read touches that edge.
    footprint.write = [
        x.floor(),
        y.floor(),
        (x + width).ceil(),
        (y + height).ceil(),
    ];
    for i in 0..2 {
        let extent = viewport[i];
        if extent < 16 * block {
            continue;
        }
        let center = lens.bounds[i] + radius;
        let (start, end) = if extent % block == 0 {
            // Include both bilinear neighbors at the coarsest sampled
            // level and a pixel for rounding, just as in the transfer.
            let pitch = block as f32;
            let reach = span + 0.5 * pitch + 1.;
            (
                ((center - reach) / pitch).floor() * pitch,
                ((center + reach) / pitch).ceil() * pitch,
            )
        } else {
            let reach = span + odd_halo(extent, block);
            (center - reach, center + reach)
        };
        footprint.read[i] = footprint.read[i].max(start);
        footprint.read[i + 2] = footprint.read[i + 2].min(end);
    }
    true
}

// The dependency bound already includes dispersion, both bilinear taps
// and the conservative filter halo on odd axes. Keep the original UVs
// and mip grid. Only restrict the source texels copied into that grid.
fn radial_blit(input: &Footprint) -> Rect {
    let mut rect = input.blit;
    for i in 0..2 {
        let start = rect[i].max(input.read[i].floor() as u32);
        let end = (rect[i] + rect[i + 2]).min(input.read[i + 2].ceil() as u32);
        if start < end {
            rect[i] = start;
            rect[i + 2] = end - start;
        }
    }
    rect
}

fn intersects(a: [f32; 4], b: [f32; 4]) -> bool {
    a[0] < b[2] && b[0] < a[2] && a[1] < b[3] && b[1] < a[3]
}

fn union(a: Rect, b: Rect) -> Rect {
    let x = a[0].min(b[0]);
    let y = a[1].min(b[1]);
    [
        x,
        y,
        (a[0] + a[2]).max(b[0] + b[2]) - x,
        (a[1] + a[3]).max(b[1] + b[3]) - y,
    ]
}

fn area(rect: Rect) -> u64 {
    u64::from(rect[2]) * u64::from(rect[3])
}

#[derive(Debug, Default, PartialEq)]
pub struct Pass {
    /// Texture rectangle. Its origin and size determine the normalized UVs.
    pub copy: Rect,
    /// Source pixels required within that rectangle, in drawable coordinates.
    pub blit: Rect,
    pub mask: u32,
    /// Required levels including the base image. A deeper cached texture may be reused.
    pub mip_levels: u32,
}

impl Pass {
    fn fit_mips(&mut self) {
        // Tiny drawables may not have enough texels for the requested chain.
        let [_, _, w, h] = self.copy;
        self.mip_levels = self.mip_levels.min(w.max(h).max(1).ilog2() + 1);
    }

    pub fn indices(&self) -> impl Iterator<Item = usize> {
        let mut mask = self.mask;
        std::iter::from_fn(move || {
            if mask == 0 {
                return None;
            }
            let i = mask.trailing_zeros();
            mask &= mask - 1;
            Some(i as usize)
        })
    }
}

#[derive(Clone, Copy, Default, PartialEq)]
struct Resolved {
    footprint: Footprint,
    radial: bool,
}

// Keep resolution and its two footprint calculations together in the
// moving-lens loop so the intermediate geometry need not cross calls.
#[inline(always)]
fn resolve(viewport: [u32; 2], (lens, circular): (Lens, bool)) -> Resolved {
    let uniform_group = circular
        && !lens.single
        && !lens.standard
        && !lens.inactive
        && !lens.contrast
        && !lens.shadow
        && lens.flags <= 1
        && lens.radius > 0.
        && lens.radius.is_finite()
        && lens.bend >= 0.
        && lens.bend.is_finite()
        && lens.frost >= 0.
        && lens.frost.is_finite()
        && lens.scale >= 0.5
        && lens.scale.is_finite();
    let mut footprint = lens.footprint(viewport, uniform_group);
    let radial = if lens.single {
        circular && radial_read(lens, viewport, &mut footprint)
    } else {
        uniform_group && clear_group_read(lens, &mut footprint)
    };
    Resolved { footprint, radial }
}

#[derive(Default)]
struct Group {
    viewport: [u32; 2],
    inputs: Vec<(Lens, bool)>,
    resolved: Vec<Resolved>,
    passes: Vec<Pass>,
}

// A frame can visit different batches in sequence. Retain two groups of
// geometry, never textures or drawable contents. Choosing a slot only
// selects the inputs to check. Both slots still require full validation.
#[derive(Default)]
pub struct PlanCache {
    current: Option<Box<Group>>,
    previous: Option<Box<Group>>,
    single: Pass,
    #[cfg(test)]
    rebuilds: usize,
}

impl PlanCache {
    pub fn prepare(
        &mut self,
        viewport: [u32; 2],
        mut profiles: impl ExactSizeIterator<Item = (Lens, bool)> + Clone,
    ) -> &[Pass] {
        // Ordinary individual buttons and moving thumbs need no dependency
        // graph, heap allocation or eviction of the last group.
        if profiles.len() == 1 {
            let Resolved {
                footprint: input,
                radial,
            } = resolve(viewport, profiles.next().unwrap());
            let blit = if radial {
                radial_blit(&input)
            } else {
                input.blit
            };
            self.single = Pass {
                copy: input.copy,
                blit,
                mask: 1,
                mip_levels: input.mip_levels,
            };
            self.single.fit_mips();
            return std::slice::from_ref(&self.single);
        }

        let len = profiles.len();
        if len == 0 {
            return &[];
        }
        assert!(len <= WINDOW);
        // The renderer hands the cache off for every batch. Exchange
        // pointers rather than moving two sets of vector headers. Keep
        // both allocations lazy for individual buttons and thumbs.
        let swapped = self.current.as_ref().is_some_and(|group| {
            if group.inputs.len() != len {
                return true;
            }
            // Preserve a different batch size. Otherwise two rows of the
            // same size can alternate in the existing slots. A first lens
            // that no longer overlaps the old one suggests a different row.
            if self
                .previous
                .as_ref()
                .is_some_and(|g| g.inputs.len() != len)
            {
                return false;
            }
            let [x, y, w, h] = group.inputs[0].0.bounds;
            let [left, top, width, height] = profiles.clone().next().unwrap().0.bounds;
            x + w <= left || y + h <= top || left + width <= x || top + height <= y
        });
        if swapped {
            std::mem::swap(&mut self.current, &mut self.previous);
        }
        let group = self.current.get_or_insert_with(Box::<Group>::default);
        let mut refresh = group.viewport != viewport || group.inputs.len() != len;

        // On a matching row a translation is cheaper to resolve in bulk.
        // Never skip validating an input: only choose between resolving
        // all footprints and comparing them individually. Keep fractional
        // motion inside an unchanged radial write on the individual path.
        if !refresh && !swapped {
            let mut check = profiles.clone();
            let head = check.next().unwrap().0.bounds;
            let old = group.inputs[0].0.bounds;
            if head[..2] != old[..2]
                && check.next().unwrap().0.bounds[..2] != group.inputs[1].0.bounds[..2]
            {
                let prior = group.resolved[0];
                let [left, top, right, bottom] = prior.footprint.write;
                let [x, y, w, h] = head;
                refresh = (!prior.radial || x < left || y < top || x + w > right || y + h > bottom)
                    && (len < 4
                        || check.clone().nth(len / 2 - 2).unwrap().0.bounds[..2]
                            != group.inputs[len / 2].0.bounds[..2])
                    && (len < 3
                        || check.nth(len - 3).unwrap().0.bounds[..2]
                            != group.inputs[len - 1].0.bounds[..2]);
            }
        }

        // On a slot switch, a moving first lens need not invalidate its
        // neighbors. Keep it in the normal dirty pass if the second lens
        // stayed fixed. Two early changes usually mean a moving layout.
        let mut first = None;
        if refresh {
            group.inputs.clear();
        } else if swapped {
            let head = profiles.next().unwrap();
            if head != group.inputs[0] {
                let second = profiles.next().unwrap();
                if second == group.inputs[1] {
                    first = Some(head);
                } else {
                    refresh = true;
                    group.inputs.clear();
                    group.inputs.extend([head, second]);
                }
            }
        }
        if refresh {
            group.viewport = viewport;
            group.inputs.extend(profiles);
            group.resolved.clear();
            group
                .resolved
                .extend(group.inputs.iter().map(|&p| resolve(viewport, p)));
        } else {
            let mut inputs = group.inputs.iter_mut().enumerate();
            let front = first.map(|input| (inputs.next().unwrap(), input));
            // On a hit after switching, one checked input is known
            // clean: the first, or the second if we just took the first.
            let dirty = inputs
                .skip(usize::from(swapped))
                .zip(profiles)
                .filter(|((_, old), next)| **old != *next);
            // Resolve a changed head last. The dependency scan below
            // still sees the complete group in original paint order.
            let dirty = dirty.chain(front);
            let mut moved_write = None;
            let mut changed = false;
            for ((index, old), next) in dirty {
                let bounds = &mut group.resolved[index];
                *old = next;
                // Subpixel movement can leave every sampling bound and
                // covered pixel unchanged. Compare until the first changed
                // footprint, then refresh all remaining dirty entries.
                let updated = resolve(viewport, next);
                if changed || *bounds != updated {
                    // A single change to raster coverage can preserve all
                    // sampling and transfer bounds. A second dirty entry
                    // after that change takes the general path.
                    let mut projected = *bounds;
                    projected.footprint.write = updated.footprint.write;
                    moved_write = (!changed && projected == updated)
                        .then_some((index, bounds.footprint.write));
                    *bounds = updated;
                    changed = true;
                }
            }
            if !changed {
                return &group.passes;
            }
            // All other reads and writes stayed fixed. When neither the old
            // nor new write can touch another lens, every pairwise dependency
            // and merge barrier is unchanged. Use one conservative envelope.
            if let Some((index, write)) = moved_write {
                let next = group.resolved[index].footprint.write;
                let swept = [
                    write[0].min(next[0]),
                    write[1].min(next[1]),
                    write[2].max(next[2]),
                    write[3].max(next[3]),
                ];
                if group.resolved.iter().enumerate().all(|(i, other)| {
                    let fp = other.footprint;
                    i == index || (!intersects(swept, fp.read) && !intersects(swept, fp.write))
                }) {
                    return &group.passes;
                }
            }
        }
        // Any changed lens may affect paint dependencies in both directions.
        #[cfg(test)]
        {
            self.rebuilds += 1;
        }
        group.passes.clear();
        // Only specialize on a rebuild. Both sizes use the same scheduler.
        if len <= COMPACT {
            group
                .passes
                .extend(plan_resolved::<COMPACT>(&group.resolved, len));
        } else {
            group
                .passes
                .extend(plan_resolved::<WINDOW>(&group.resolved, len));
        }
        &group.passes
    }
}

/// Schedule only lenses independent of every earlier, still pending lens.
/// A later write must not change an earlier read, even when the earlier
/// lens could not fit this pass. A pass never copies more than separate draws.
pub fn plan(viewport: [u32; 2], lenses: impl Iterator<Item = Lens>) -> impl Iterator<Item = Pass> {
    plan_tagged(viewport, lenses.map(|lens| (lens, false)))
}

/// The boolean identifies an ordinary Metal profile with circular corners.
/// Verify the optical and geometric constraints separately for each lens.
pub fn plan_tagged(
    viewport: [u32; 2],
    lenses: impl Iterator<Item = (Lens, bool)>,
) -> impl Iterator<Item = Pass> {
    let mut inputs = [Resolved::default(); WINDOW];
    let mut len = 0;
    for lens in lenses {
        inputs[len] = resolve(viewport, lens);
        len += 1;
    }
    plan_resolved::<WINDOW>(inputs, len)
}

// A short row is cheaper to check directly. For larger groups reject
// disjoint pairs with one test covering all three dependency directions.
// Specialize the loop so small groups need no extra storage or branches.
#[inline(always)]
fn dependencies<const FILTER: bool, const N: usize>(inputs: &[Resolved]) -> ([u32; N], bool) {
    let mut can_merge = true;
    let mut blocked = [0_u32; N];
    let mut envelope = [[0.; 4]; N];
    for (i, input) in inputs.iter().enumerate() {
        let next = input.footprint;
        let rect = [
            next.read[0].min(next.write[0]),
            next.read[1].min(next.write[1]),
            next.read[2].max(next.write[2]),
            next.read[3].max(next.write[3]),
        ];
        envelope[i] = rect;

        for (j, prev) in inputs[..i].iter().enumerate().rev() {
            if FILTER && !intersects(rect, envelope[j]) {
                continue;
            }
            let prev = prev.footprint;
            let barrier = intersects(next.read, prev.write) || intersects(next.write, prev.write);
            can_merge &= !barrier;
            if barrier || intersects(prev.read, next.write) {
                blocked[i] |= 1 << j;
                // Scanning backwards, j can already be waiting for the
                // entire remaining prefix. Its dependencies then also
                // precede i. Keep scanning while a read of an earlier
                // write could still rule out merging the finished strips.
                if FILTER && !can_merge && blocked[j] == (1 << j) - 1 {
                    blocked[i] |= blocked[j];
                    break;
                }
            }
        }
    }
    (blocked, can_merge)
}

// Borrow cached footprints in place. A standalone plan owns its short input
// array because the returned iterator outlives the call to plan_tagged.
fn plan_resolved<const N: usize>(
    storage: impl AsRef<[Resolved]>,
    len: usize,
) -> impl Iterator<Item = Pass> {
    debug_assert!(len <= N && N <= WINDOW);
    let inputs = &storage.as_ref()[..len];
    let mut transfers = [[0; 4]; N];
    let mut radial = 0_u32;
    let mut can_merge = true;
    for (i, input) in inputs.iter().enumerate() {
        let next = input.footprint;
        if input.radial {
            radial |= 1 << i;
            transfers[i] = radial_blit(&next);
        } else {
            can_merge = false;
            transfers[i] = next.blit;
        }
        can_merge &= next.mip_levels == inputs[0].footprint.mip_levels;
    }
    let (blocked, merge_allowed) = if N >= 8 && len >= 8 {
        dependencies::<true, N>(inputs)
    } else {
        dependencies::<false, N>(inputs)
    };
    can_merge &= merge_allowed;
    let mut pending = ((1_u64 << len) - 1) as u32;
    let mut passes = std::iter::from_fn(move || {
        if pending == 0 {
            return None;
        }
        let inputs = &storage.as_ref()[..len];
        let first = pending.trailing_zeros() as usize;
        let mut pass = Pass {
            copy: inputs[first].footprint.copy,
            blit: inputs[first].footprint.blit,
            mask: 1 << first,
            mip_levels: inputs[first].footprint.mip_levels,
        };
        // Visit only the remaining candidates in paint order. Keep pending
        // intact until the pass is complete, including its first draw.
        let mut later = pending & (pending - 1);
        while later != 0 {
            let i = later.trailing_zeros() as usize;
            later &= later - 1;
            if blocked[i] & pending != 0 {
                continue;
            }
            let input = inputs[i].footprint;
            let combined = union(pass.copy, input.copy);
            if area(combined) <= area(pass.copy) + area(input.copy) {
                pass.copy = combined;
                pass.blit = union(pass.blit, input.blit);
                pass.mask |= 1 << i;
                pass.mip_levels = pass.mip_levels.max(input.mip_levels);
            }
        }
        pass.fit_mips();
        pending &= !pass.mask;
        Some(pass)
    })
    .peekable();

    // A single lens on the next row may be too expensive to add to a
    // wide strip. Two complete strips can still touch. A later write
    // cannot overtake an earlier read, but can share its snapshot as
    // both reads happen before either write. All writes must be disjoint,
    // no lens may read an earlier write and all must use the same depth.
    // Keep both the texture area and the transfer cost bounded.
    std::iter::from_fn(move || {
        let mut pass = passes.next()?;
        if can_merge {
            while let Some(next) = passes.peek() {
                let copy = union(pass.copy, next.copy);
                let blit = union(pass.blit, next.blit);
                if area(copy) > area(pass.copy) + area(next.copy)
                    || area(blit) > area(pass.blit) + area(next.blit)
                {
                    break;
                }
                pass.copy = copy;
                pass.blit = blit;
                pass.mask |= next.mask;
                passes.next();
            }
        }
        // Preserve the strip merge decisions. Trimming a row before
        // scheduling could split one snapshot into several mip chains.
        if pass.mask & radial != 0 {
            pass.blit = pass.indices().map(|i| transfers[i]).reduce(union).unwrap();
        }
        Some(pass)
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn moving_region_covers_all_taps_and_preserves_mip_phase() {
        for extent in [1, 17, 640, 1080, 1920, 3840] {
            for pad in [1., 13.25, 115., 275.5] {
                let len = 95.5;
                let width = axis(extent, 0., len, pad, ALIGN).1;
                for step in -95..=extent as i32 {
                    let left = step as f32 + 0.25;
                    let (start, size) = axis(extent, left, len, pad, ALIGN);
                    assert_eq!(size, width);
                    assert!(start + size <= extent);
                    if extent % ALIGN != 0 {
                        assert_eq!((start, size), (0, extent));
                    } else {
                        assert_eq!((start | size) % ALIGN, 0);
                    }
                    assert!(start == 0 || start as f32 <= left - pad - 16.);
                    assert!(
                        start + size == extent || (start + size) as f32 >= left + len + pad + 16.
                    );
                }
            }
        }
    }

    fn circle(x: f32, y: f32) -> Lens {
        Lens {
            bounds: [x, y, 96., 96.],
            scale: 2.,
            bend: 90.,
            frost: 16.,
            strength: 0.5,
            radius: 48.,
            flags: 0,
            single: true,
            standard: false,
            inactive: false,
            contrast: false,
            shadow: false,
        }
    }

    #[test]
    fn flat_materials_only_copy_the_face_and_its_filtered_edge() {
        let plate = Lens {
            standard: true,
            single: false,
            bend: 0.,
            strength: 1.,
            frost: 27.,
            ..circle(80.5, 48.25)
        };
        for view in [[256, 192], [257, 193]] {
            let flat = plate.footprint(view, false);
            let sharp = Lens {
                strength: 0.47,
                frost: 0.,
                ..plate
            }
            .footprint(view, false);
            let blurred = Lens {
                strength: 0.9951,
                ..plate
            }
            .footprint(view, false);
            assert_eq!(flat.blit, sharp.blit);
            assert_eq!(flat.blit, [76, 43, 105, 106]);
            assert!(area(flat.blit) < area(blurred.blit));
            assert_eq!(blurred.mip_levels, 5);
        }

        // Shared buckets need one copy per independent row. Moving
        // the second face across the first must restore paint order.
        let mut grid = [plate; 24];
        for (i, lens) in grid.iter_mut().enumerate() {
            lens.bounds[0] = 47.5 + (i % 6) as f32 * 150.;
            lens.bounds[1] = 47.25 + (i / 6) as f32 * 150.;
        }
        let mut cache = PlanCache::default();
        for distance in [150., 64., 150.] {
            grid[1].bounds[0] = grid[0].bounds[0] + distance;
            let row = grid.iter().map(|lens| (*lens, false));
            let passes = cache.prepare([1920, 1080], row);
            assert_eq!(passes[0].mask & 3, if distance == 64. { 1 } else { 3 });
            if distance == 150. {
                assert_eq!(passes.len(), 4);
            }
        }
    }

    #[test]
    fn uncapped_rays_refresh_beyond_the_short_edge() {
        let mut p = [0.; 28];
        p[..9].copy_from_slice(&[199.5, 99.55, 60., 12., 12., 1., 45., 0., 0.5]);
        p[15] = 1.;
        let capsule = Lens::from(&p);
        assert!(capsule.inward_padding().is_some());
        for (radius, depth, spread) in [(13., 0., 0.), (12., -10., 12.)] {
            p[4] = radius;
            p[18] = depth;
            p[16] = spread;
            let lens = Lens::from(&p);
            assert!(lens.inward_padding().is_none());
            let fp = lens.footprint([640, 480], false);
            assert!(fp.blit[1] as f32 <= 99.55 + 12. - 45. - spread);
            assert!(fp.blit[1] < capsule.footprint([640, 480], false).blit[1]);
        }
    }

    #[test]
    fn shaped_lenses_keep_the_full_ray_and_do_not_turn_a_corner_into_a_shadow() {
        let mut base = [0.; 28];
        base[..9].copy_from_slice(&[520., 430., 96., 60., 60., 1., 45., 8., 0.5]);
        base[15] = 1.;
        base[16] = 0.125; // dispersion
        base[21..25].copy_from_slice(&[1., 2., 3., 4.]);
        let regular = Lens::from(&base);
        assert!(regular.inward_padding().is_some());
        for (shape, radii, expected_radius) in [
            (32, [60.; 4], 60.),
            (64, [0., 48., 32., 10.], 48.),
            (128, [94., 18., 12., 24.], 60.),
        ] {
            let mut p = base;
            Lens::apply_shape(&mut p, shape, radii);
            assert_eq!(&p[5..19], &base[5..19]);
            assert_eq!(&p[21..25], &base[21..25]);
            if shape != 32 {
                assert_eq!([p[20], p[25], p[26], p[27]], radii);
            }
            let lens = Lens::from(&p);
            assert_eq!(lens.flags, shape);
            assert_eq!(lens.radius, expected_radius);
            assert!(!lens.shadow && lens.single);
            assert_eq!(lens.sampled_mip(), regular.sampled_mip());
            assert!(lens.inward_padding().is_none());
            assert!(!circular_profile(shape, 1, 0., 0., [0.; 3]));
        }
        // Groups continue to use their original join fields.
        base[15] = 2.;
        base[27] = 0.25;
        let group = Lens::from(&base);
        assert!(group.shadow && !group.single);
    }

    #[test]
    fn regular_groups_trim_only_the_transfer() {
        let lens = Lens {
            single: false,
            bounds: [520.25, 324.5, 880., 96.],
            ..circle(0., 0.)
        };
        for view in [[1920, 1080], [1918, 1078], [3840, 2160]] {
            let column = Lens {
                flags: 1,
                bounds: [520.25, 100.5, 96., 880.],
                ..lens
            };
            for row in [lens, column] {
                let mut original = resolve(view, (row, false)).footprint;
                let trimmed = resolve(view, (row, true));
                assert!(!trimmed.radial && area(trimmed.footprint.blit) < area(original.blit));
                original.blit = trimmed.footprint.blit;
                assert!(original == trimmed.footprint);
                for i in 0..2 {
                    // 3 px edge allowance, 51.36 px bend and 24 px outer tap.
                    let start = row.bounds[i];
                    let end = start + row.bounds[i + 2];
                    assert!(original.blit[i] as f32 <= start - 78.36);
                    assert!((original.blit[i] + original.blit[i + 2]) as f32 >= end + 78.36);
                }
            }
            for alternate in [
                Lens {
                    strength: 0.49,
                    ..lens
                },
                Lens {
                    shadow: true,
                    ..lens
                },
                Lens {
                    contrast: true,
                    ..lens
                },
                Lens {
                    inactive: true,
                    ..lens
                },
                Lens { flags: 2, ..lens },
                Lens { bend: -1., ..lens },
            ] {
                assert!(
                    resolve(view, (alternate, true)).footprint == alternate.footprint(view, false)
                );
            }
        }
    }

    #[test]
    fn clear_group_only_relaxes_uniform_base_level_reads() {
        let mut lens = Lens {
            single: false,
            radius: 44.,
            strength: 0.,
            frost: 0.9,
            bounds: [201.25, 255.5, 192., 88.],
            ..circle(0., 0.)
        };
        let view = [1281, 719];
        let plan = |a, allowed| resolve(view, (a, allowed));
        assert!(!plan(lens, false).radial);
        assert!(plan(lens, true).radial);
        assert!(
            area(radial_blit(&plan(lens, true).footprint)) < area(lens.footprint(view, false).blit)
        );
        for alternate in [
            Lens {
                strength: 0.01,
                ..lens
            },
            Lens {
                frost: 1.01,
                ..lens
            },
            Lens {
                shadow: true,
                ..lens
            },
            Lens {
                standard: true,
                ..lens
            },
            Lens {
                contrast: true,
                ..lens
            },
            Lens {
                inactive: true,
                ..lens
            },
            Lens { flags: 2, ..lens },
            Lens { bend: -1., ..lens },
            Lens {
                single: true,
                ..lens
            },
        ] {
            assert!(!plan(alternate, true).radial);
        }
        lens.flags = 1;
        assert!(plan(lens, true).radial);
        assert!(circular_profile(1, 2, 32., 26., [0.; 3]));
        assert!(!circular_profile(0, 3, 32., 0., [36., 60., 44.]));
        assert!(!circular_profile(0, 1, 32., 1., [0.; 3]));
        assert!(!circular_profile(0, 1, 32., 0., [0., 0., -1.]));
        assert!(!circular_profile(0, 2, -1., 0., [0.; 3]));
    }

    #[test]
    fn moving_clear_rows_share_at_the_filter_boundary_but_do_not_cross_it() {
        let mut cache = PlanCache::default();
        let viewport = [2048, 768];
        for vertical in [false, true] {
            for shift in [0., 0.25, 0.5, 0.75, 1., -0.25, 0.] {
                for (pitch, expected) in [(256., 1), (254., 2), (256., 1)] {
                    let row = [0., pitch].map(|dx| {
                        let mut bounds = [112. + dx + shift, 96. + shift, 192., 88.];
                        if vertical {
                            bounds.swap(0, 1);
                            bounds.swap(2, 3);
                        }
                        let lens = Lens {
                            bounds,
                            single: false,
                            flags: u8::from(vertical),
                            radius: 44.,
                            strength: 0.,
                            frost: 0.9,
                            ..circle(0., 0.)
                        };
                        (lens, true)
                    });
                    let passes = cache.prepare(viewport, row.into_iter());
                    assert_eq!(passes.len(), expected, "{vertical} {shift} {pitch}");
                    assert_eq!(
                        passes,
                        plan_tagged(viewport, row.into_iter()).collect::<Vec<_>>()
                    );
                }
            }
        }
    }

    #[test]
    fn clear_group_transfers_cover_the_outermost_bilinear_taps() {
        let viewport = [2048, 1536];
        for scale in [0.5_f32, 1., 1.25, 1.5, 2.] {
            for radius in [12., 22., 34.6, 38.] {
                for gain in [0., 0.5, 1., 2.] {
                    for shift in [0., 0.01, 0.5, 0.99] {
                        let lens = Lens {
                            scale,
                            bounds: [
                                412. + shift,
                                312. - shift,
                                290. * scale,
                                2. * radius * scale,
                            ],
                            single: false,
                            radius: radius * scale,
                            strength: 0.,
                            frost: 0.45 * scale,
                            bend: gain * 45. * scale,
                            ..circle(0., 0.)
                        };
                        let input = resolve(viewport, (lens, true));
                        assert!(input.radial);
                        let fp = input.footprint;
                        let blit = radial_blit(&fp);
                        let ray = (1.30 * radius).min(45.) * gain * scale + lens.frost;
                        for axis in 0..2 {
                            let lo = (lens.bounds[axis] - scale.ceil()).floor();
                            let hi =
                                (lens.bounds[axis] + lens.bounds[axis + 2] + scale.ceil()).ceil();
                            assert_eq!((fp.write[axis], fp.write[axis + 2]), (lo, hi));
                            // Include both neighbors even if a shifted join
                            // points outwards on the first or last pixel.
                            for u in [lo + 0.5 - ray, hi - 0.5 + ray] {
                                let first = (u - 0.5).floor();
                                assert!(fp.read[axis] <= first && first + 2. <= fp.read[axis + 2]);
                                assert!(blit[axis] as f32 <= first);
                                assert!(first + 2. <= (blit[axis] + blit[axis + 2]) as f32);
                            }
                        }
                    }
                }
            }
        }
    }

    #[test]
    fn short_rows_preserve_order_and_transfers_across_the_capacity_boundary() {
        let mut cache = PlanCache::default();
        for view in [[1920, 1080], [1918, 1078]] {
            for len in [COMPACT, COMPACT + 1, COMPACT, 2, COMPACT + 1, COMPACT] {
                for shift in [0., 0.25, 1., 17.] {
                    let mut row: Vec<_> = (0..len)
                        .map(|i| (circle(70. + shift + 128. * i as f32, 96.), true))
                        .collect();
                    // The highest bit belongs to an ordinary shallow lens
                    // that overlaps the very first draw in paint order.
                    let last = &mut row[len - 1];
                    last.0.bounds[0] = 123. + shift;
                    last.0.frost = 0.;
                    last.1 = false;
                    let expected: Vec<_> = plan_tagged(view, row.iter().copied()).collect();
                    assert_ne!(expected[0].mask & 1, 0);
                    assert_eq!(expected[0].mask & (1 << (len - 1)), 0);
                    assert_eq!(cache.prepare(view, row.iter().copied()), expected);
                }
            }
        }
    }

    #[test]
    fn backward_scan_keeps_early_merge_barriers_and_skips_only_forced_draws() {
        fn rect(x: f32) -> [f32; 4] {
            [x, 0., x + 1., 1.]
        }
        let mut inputs = [Resolved::default(); 5];
        for (i, input) in inputs.iter_mut().enumerate() {
            input.footprint.write = rect(i as f32);
            input.footprint.read = rect(i as f32);
        }
        // Earlier reads of later writes block reordering but still allow
        // sharing one snapshot. Lens 2 first encounters lens 1's read.
        inputs[0].footprint.read = rect(1.);
        inputs[1].footprint.read = rect(2.);
        let (blocked, merge) = dependencies::<true, WINDOW>(&inputs);
        assert!(merge);
        assert_eq!(&blocked[..3], &[0, 1, 2]);

        // The same pair must not hide a read of lens 0's earlier write.
        inputs[2].footprint.read = rect(0.);
        // Lens 4 depends on 2 and therefore 0 and 1, but not on 3.
        inputs[4].footprint.read = rect(2.);
        let (blocked, merge) = dependencies::<true, WINDOW>(&inputs);
        assert!(!merge);
        assert_eq!(&blocked[..5], &[0, 1, 3, 0, 7]);
        assert_eq!(dependencies::<false, WINDOW>(&inputs).0[4], 4);
    }

    #[test]
    fn filtered_dependencies_preserve_every_order_and_merge_barrier() {
        // Compare the full predecessor sets, including transitive edges.
        // Each predecessor has a smaller index so one forward pass suffices.
        fn closure((mut blocked, merge): ([u32; WINDOW], bool)) -> ([u32; WINDOW], bool) {
            for i in 0..WINDOW {
                let mut bits = blocked[i];
                while bits != 0 {
                    let j = bits.trailing_zeros() as usize;
                    assert!(j < i);
                    blocked[i] |= blocked[j];
                    bits &= bits - 1;
                }
            }
            (blocked, merge)
        }
        let mut profiles = [(circle(0., 0.), true); WINDOW];
        for view in [[1920, 1080], [1918, 1078], [960, 640], [17, 1]] {
            for step in 0..96 {
                let chain = step % (WINDOW + 1);
                for (i, profile) in profiles.iter_mut().enumerate() {
                    // Start with a chain of overlapping writes. Later entries
                    // include sparse rows, clipped edges and long-range reads.
                    let mut lens = if i < chain {
                        circle(12. + 80. * i as f32, 24.)
                    } else {
                        circle(
                            ((i * 151 + step * 19) % 1399) as f32 - 60.25,
                            ((i * 347 + step * 73) % 769) as f32 - 53.5,
                        )
                    };
                    if i >= chain {
                        lens.shadow = (i + step) % 5 == 0;
                        lens.flags = if (i + step) % 11 == 0 { 3 } else { 0 };
                        lens.frost = [0., 2., 8., 16.][(i + step) % 4];
                    }
                    *profile = (lens, (i + step) % 3 != 0);
                }
                let inputs = profiles.map(|p| resolve(view, p));
                for len in 0..=WINDOW {
                    let group = &inputs[..len];
                    assert_eq!(
                        closure(dependencies::<true, WINDOW>(group)),
                        closure(dependencies::<false, WINDOW>(group)),
                        "view={view:?}, step={step}, len={len}"
                    );
                }
            }
        }
    }

    #[test]
    fn cached_passes_follow_geometry_optics_and_paint_order() {
        let mut cache = PlanCache::default();
        let mut check = |viewport, profiles: &[(Lens, bool)]| {
            let expected: Vec<_> = plan_tagged(viewport, profiles.iter().copied()).collect();
            for _ in 0..2 {
                assert_eq!(cache.prepare(viewport, profiles.iter().copied()), expected);
            }
        };
        let grid: Vec<_> = (0..WINDOW)
            .map(|i| {
                (
                    circle(42.25 + 112. * (i % 8) as f32, 50. + 128. * (i / 8) as f32),
                    true,
                )
            })
            .collect();
        for viewport in [[1920, 1080], [1919, 1079], [3840, 2160], [3, 1], [1, 1]] {
            for count in 0..=WINDOW {
                let mut profiles = grid[..count].to_vec();
                check(viewport, &profiles);
                if count == 0 {
                    continue;
                }
                let i = count - 1;
                profiles[i].1 = false;
                check(viewport, &profiles);
                profiles[i].0.bounds[0] += 0.125;
                check(viewport, &profiles);
                profiles[i].0.frost = 0.;
                profiles[i].0.strength = 0.;
                check(viewport, &profiles);
                profiles[i].0.shadow = true;
                profiles[i].0.flags = 3;
                check(viewport, &profiles);
                profiles.reverse();
                check(viewport, &profiles);
            }
        }
    }

    #[test]
    fn isolated_write_motion_reuses_passes_until_a_dependency_or_transfer_changes() {
        let viewport = [1920, 1080];
        let mut cache = PlanCache::default();
        let mut check = |x, neighbor, rebuilds| {
            let group = [
                (circle(160., 324.), true),
                (circle(x, 324.), true),
                (circle(neighbor, 324.), true),
            ];
            let fresh = plan_tagged(viewport, group.into_iter()).collect::<Vec<_>>();
            assert_eq!(cache.prepare(viewport, group.into_iter()), fresh);
            assert_eq!(cache.rebuilds, rebuilds, "x={x}, neighbor={neighbor}");
            assert!(cache.current.as_ref().unwrap().resolved[1] == resolve(viewport, group[1]));
        };
        check(528., 800., 1);
        check(529., 800., 1);
        check(528., 800., 1);
        check(544., 800., 2);
        // A read begins at x=624. The center lens ends at 624 at rest.
        // Expanding its write by one pixel now crosses that dependency.
        check(528., 632., 3);
        check(529., 632., 4);
        check(528., 632., 5);
    }

    #[test]
    fn fractional_travel_tracks_pixel_boundaries_in_both_directions() {
        let mut cache = PlanCache::default();
        for size in [[1920, 1080], [1918, 1078], [3840, 2160]] {
            let mut stable = 0;
            let mut dirty = 0;
            for step in (0..128).chain((0..128).rev()) {
                let row = (0..WINDOW)
                    .map(|i| {
                        let x = 520. + 112. * (i % 8) as f32 + step as f32 * 0.25;
                        let y = 324. + 168. * (i / 8) as f32;
                        (circle(x, y), true)
                    })
                    .collect::<Vec<_>>();
                let current = cache.current.as_ref();
                let same = current.is_some_and(|group| {
                    group.viewport == size
                        && row
                            .iter()
                            .zip(&group.resolved)
                            .all(|(&p, old)| resolve(size, p) == *old)
                });
                let expected = plan_tagged(size, row.iter().copied()).collect::<Vec<_>>();
                let moved = current.is_none_or(|group| group.inputs != row);
                let rebuilds = cache.rebuilds;
                assert_eq!(cache.prepare(size, row.iter().copied()), expected);
                assert_eq!(cache.rebuilds - rebuilds, usize::from(!same));
                assert!(cache.current.as_ref().unwrap().inputs == row);
                if same {
                    stable += usize::from(moved);
                } else {
                    dirty += 1;
                }
            }
            assert!(dirty > 1);
            if size[0] % ALIGN == 0 {
                assert!(stable > 1);
            }
        }
    }

    #[test]
    fn movement_in_two_lenses_and_alternating_groups_preserves_dependencies() {
        let mut cache = PlanCache::default();
        let size = [1920, 1080];
        for count in [32, 8, 32, 8, 8, 8, 8, 8] {
            for i in 0..64 {
                let mut group: Vec<_> = (0..count)
                    .map(|k| {
                        (
                            circle(64. + 112. * (k % 8) as f32, 40. + 168. * (k / 8) as f32),
                            true,
                        )
                    })
                    .collect();
                // First move one lens inside the same pixel. Later lenses
                // cross one another, switch depth and occasionally lose the
                // circular eligibility bit during the same update.
                group[0].0.bounds[0] += if i % 2 == 0 { 0.25 } else { 0.5 };
                group[1].0.bounds[0] += i as f32 * 3.;
                group[2].0.frost = if i % 4 == 0 { 4. } else { 16. };
                group[3].1 = i % 3 != 0;
                group[count - 1].0.bounds[0] -= i as f32 * 4.;
                let expected = plan_tagged(size, group.iter().copied()).collect::<Vec<_>>();
                assert_eq!(cache.prepare(size, group.iter().copied()), expected);
                assert!(
                    cache
                        .current
                        .as_ref()
                        .unwrap()
                        .resolved
                        .iter()
                        .zip(group)
                        .all(|(prev, next)| *prev == resolve(size, next))
                );
            }
        }
    }

    #[test]
    fn whole_row_motion_and_sparse_edits_keep_every_footprint_current() {
        let size = [1920, 1080];
        let mut cache = PlanCache::default();
        for count in [2, 3, COMPACT, COMPACT + 1, WINDOW] {
            for tagged in [false, true] {
                let mut row: Vec<_> = (0..count)
                    .map(|i| {
                        (
                            circle(140. + 112. * (i % 8) as f32, 200. + 168. * (i / 8) as f32),
                            tagged,
                        )
                    })
                    .collect();
                for step in 0..12 {
                    // Cover a full translation, a pair of moving handles,
                    // a changed interior with stable endpoints, and a
                    // simultaneous change to the final lens's sample depth.
                    match step % 4 {
                        0 => {
                            for item in &mut row {
                                item.0.bounds[0] += 1.25;
                            }
                        }
                        1 => {
                            for item in &mut row[..2] {
                                item.0.bounds[1] += 0.25;
                            }
                        }
                        2 => row[count / 2].0.bounds[0] -= 72.,
                        _ => {
                            row[0].0.bounds[0] -= 2.;
                            row[1].0.bounds[1] += 4.;
                            row[count - 1].0.frost = if step == 7 { 16. } else { 4. };
                        }
                    }
                    let profiles = row.iter().copied();
                    let fresh: Vec<_> = plan_tagged(size, profiles.clone()).collect();
                    assert_eq!(cache.prepare(size, profiles), fresh);
                    let cached = cache.current.as_ref().unwrap();
                    assert!(cached.inputs == row);
                    assert!(
                        cached
                            .resolved
                            .iter()
                            .copied()
                            .eq(row.iter().map(|&p| resolve(size, p)))
                    );
                }
            }
        }
    }

    #[test]
    fn single_lenses_leave_the_group_intact_and_need_no_heap() {
        let mut cache = PlanCache::default();
        let a = circle(48., 48.);
        let b = circle(160., 48.);
        let viewport = [1920, 1080];
        cache.prepare(viewport, [(a, true)].into_iter());
        assert!(cache.current.is_none() && cache.previous.is_none());
        cache.prepare(viewport, [(a, true), (b, true)].into_iter());
        cache.prepare(viewport, [(b, false)].into_iter());
        assert!(cache.current.as_ref().unwrap().inputs == [(a, true), (b, true)]);
        assert_eq!(cache.current.as_ref().unwrap().resolved.len(), 2);
        assert_eq!(cache.current.as_ref().unwrap().passes.len(), 1);
    }

    #[test]
    fn alternating_sizes_validate_both_slots_and_evict_the_older_group() {
        let mut cache = PlanCache::default();
        let mut check = |count, width, shift, rebuilds| {
            let view = [width, 1080];
            let group = (0..count)
                .map(|i| {
                    let dx = if i == count - 1 { shift } else { 0. };
                    (circle(64. + 112. * i as f32 + dx, 128.), true)
                })
                .collect::<Vec<_>>();
            let expected = plan_tagged(view, group.iter().copied()).collect::<Vec<_>>();
            assert_eq!(cache.prepare(view, group.iter().copied()), expected);
            assert_eq!(cache.rebuilds, rebuilds);
        };
        check(3, 1920, 0., 1);
        check(8, 1920, 0., 2);
        check(1, 1920, 0., 2);
        check(0, 1920, 0., 2);
        check(3, 1920, 0., 2);
        check(8, 1920, 32., 3);
        check(3, 1918, 0., 4);
        check(8, 1920, 32., 4);
        check(5, 1920, 0., 5);
        check(8, 1920, 32., 5);
        check(3, 1918, 0., 6);
    }

    #[test]
    fn equal_size_rows_preserve_both_slots_and_validate_the_selected_row() {
        let mut cache = PlanCache::default();
        let mut visit = |x, y, last, count, width, rebuilds| {
            let viewport = [width, 1080];
            let row = (0..count).map(|i| {
                let left = if i == 0 { x } else { last + 240. * i as f32 };
                (circle(left, y), true)
            });
            let expected = plan_tagged(viewport, row.clone()).collect::<Vec<_>>();
            assert_eq!(cache.prepare(viewport, row.clone()), expected);
            assert_eq!(cache.rebuilds, rebuilds);
            let group = cache.current.as_ref().unwrap();
            assert!(group.inputs.iter().copied().eq(row.clone()));
            assert!(
                group
                    .resolved
                    .iter()
                    .copied()
                    .eq(row.map(|p| resolve(viewport, p)))
            );
        };
        visit(528., 324., 560., 2, 1920, 1);
        visit(528., 420., 560., 2, 1920, 2);
        // Touching edges select different slots. The returning first lens
        // moves inside its transfer. Updating the other row's tail must
        // still change the plan even when the first lens matches exactly.
        visit(529., 324., 560., 2, 1920, 2);
        visit(528., 420., 608., 2, 1920, 3);
        visit(528., 324., 560., 2, 1920, 3);
        visit(528., 420., 608., 2, 1918, 4);
        // A third layout can miss both slots. A disjoint head must leave
        // the other slot intact when it belongs to a different group size.
        visit(128., 420., 560., 2, 1920, 5);
        visit(528., 420., 608., 2, 1918, 5);
        visit(528., 420., 608., 3, 1918, 6);
        visit(128., 420., 560., 3, 1920, 7);
        visit(528., 420., 608., 2, 1918, 7);
    }

    #[test]
    fn alternating_batches_reuse_a_moving_head_and_check_the_tail() {
        let mut cache = PlanCache::default();
        let viewport = [1920, 1080];
        let mut visit = |positions: &[f32], rebuilds| {
            let row = positions.iter().map(|&x| (circle(x, 324.), true));
            let expected = plan_tagged(viewport, row.clone()).collect::<Vec<_>>();
            assert_eq!(cache.prepare(viewport, row.clone()), expected);
            assert_eq!(cache.rebuilds, rebuilds);
            let group = cache.current.as_ref().unwrap();
            assert!(group.inputs.iter().copied().eq(row.clone()));
            assert!(
                group
                    .resolved
                    .iter()
                    .copied()
                    .eq(row.map(|p| resolve(viewport, p)))
            );
        };
        visit(&[528., 800.], 1);
        visit(&[528., 800., 1104.], 2);
        // The first lens moves one covered pixel without touching another
        // read or resizing the transfer. The two-lens case has no tail.
        visit(&[529., 800.], 2);
        visit(&[529., 800., 1104.], 2);
        // Two changed leading inputs take the bulk path. A changing tail
        // after the steady second input must also invalidate the passes.
        visit(&[530., 801.], 3);
        visit(&[528., 800., 1200.], 4);
        visit(&[530., 801.], 4);
        visit(&[530., 801., 1300.], 5);
    }

    #[test]
    fn changing_only_viewport_recomputes_every_sampling_region() {
        let mut cache = PlanCache::default();
        let row = [(circle(48., 48.), true), (circle(160., 48.), true)];
        for size in [
            [1920, 1080],
            [1919, 1079],
            [3, 1],
            [3840, 2160],
            [1920, 1080],
        ] {
            let expected = plan_tagged(size, row.into_iter()).collect::<Vec<_>>();
            assert_eq!(cache.prepare(size, row.into_iter()), expected);
        }
    }

    #[test]
    fn shallow_crops_preserve_every_sampled_mip_even_at_the_far_edge() {
        // Fractional LOD reads both neighbors. A custom finish can change
        // the highest level without changing the strength preset.
        for (strength, frost, block) in [
            (0., 0.9, 1),
            (0.01, 0.9, 2),
            (0., 1.01, 2),
            (0.2, 2.01, 4),
            (0.5, 8., 8),
            (0.5, 8.01, 16),
        ] {
            let lens = Lens {
                strength,
                frost,
                ..circle(700., 100.)
            };
            assert_eq!(1 << lens.sampled_mip(), block);
            for height in 1072..=1088 {
                for y in [-22.25, 407.5, height as f32 - 42.25] {
                    let lens = Lens {
                        strength,
                        frost,
                        ..circle(700., y)
                    };
                    let [_, top, _, size] = lens.footprint([1920, height], false).copy;
                    if height % block == 0 {
                        assert!(size < height);
                        assert_eq!(top % block, 0);
                        assert_eq!(size % block, 0);
                        assert!(top == 0 || top as f32 <= y - frost - block as f32);
                        assert!(
                            top + size == height
                                || (top + size) as f32 >= y + 96. + frost + block as f32
                        );
                    } else {
                        assert_eq!((top, size), (0, height));
                    }
                }
            }
        }
    }

    #[test]
    fn mixed_depth_union_and_secondary_rays_keep_their_phase() {
        let clear = Lens {
            strength: 0.,
            bend: 0.,
            frost: 0.9,
            ..circle(500., 1008.)
        };
        let regular = Lens {
            frost: 8.,
            ..circle(500., 768.)
        };
        let viewport = [1920, 1080];
        let passes: Vec<_> = plan(viewport, [regular, clear].into_iter()).collect();
        assert_eq!(passes.len(), 1);
        assert_eq!(passes[0].mip_levels, 4);
        let [_, y, _, h] = passes[0].copy;
        assert_eq!((y % 8, h % 8, y + h), (0, 0, 1080));
        let check = |lens: Lens, depth: u32| {
            let pass = plan(viewport, [lens].into_iter()).next().unwrap();
            assert_eq!(pass.mip_levels, depth + 1);
            // 1080 is divisible by eight but not sixteen. Only the deepest
            // filter needs every row to preserve the viewport's texel phase.
            assert_eq!(pass.copy[3] == 1080, depth == 4);
        };
        let button = Lens { flags: 2, ..clear };
        let group = Lens {
            single: false,
            ..clear
        };
        let inactive = Lens {
            inactive: true,
            ..clear
        };
        check(button, 0);
        check(
            Lens {
                scale: 3.,
                frost: 0.,
                ..button
            },
            1,
        );
        check(
            Lens {
                strength: 0.5,
                ..button
            },
            4,
        );
        check(
            Lens {
                contrast: true,
                strength: 0.5,
                ..button
            },
            1,
        );
        check(group, 0);
        let plate = Lens {
            standard: true,
            strength: 1.,
            frost: 13.5,
            ..group
        };
        check(plate, 0);
        check(
            Lens {
                strength: 0.99,
                ..plate
            },
            4,
        );
        check(
            Lens {
                standard: true,
                strength: 0.5,
                ..group
            },
            0,
        );
        for (scale, depth) in [(0.25, 2), (1., 3), (1.25, 4)] {
            check(
                Lens {
                    strength: 0.5,
                    scale,
                    ..group
                },
                depth,
            );
        }
        check(inactive, 3);
        check(
            Lens {
                contrast: true,
                ..inactive
            },
            3,
        );
        check(
            Lens {
                scale: 2.01,
                ..inactive
            },
            4,
        );
    }

    #[test]
    fn filtering_follows_pass_members_even_when_the_planner_skips_a_draw() {
        let clear = Lens {
            strength: 0.,
            frost: 0.9,
            ..circle(480., 300.)
        };
        let far = Lens {
            bounds: [800., 300., 96., 96.],
            ..clear
        };
        let detail = Lens {
            strength: 0.01,
            ..far
        };
        let blocked = Lens {
            strength: 1.,
            frost: 60.,
            ..clear
        };
        // The overlapping Frosted lens cannot join the first snapshot. Its
        // depth must neither force extra work nor be lost when it runs next.
        let schedule = |lenses: &[Lens]| {
            plan([1920, 1080], lenses.iter().copied())
                .map(|p| (p.mask, p.mip_levels))
                .collect::<Vec<_>>()
        };
        assert_eq!(schedule(&[clear, blocked, far]), [(0b101, 1), (0b010, 5)]);
        assert_eq!(schedule(&[clear, detail]), [(3, 2)]);
        assert_eq!(schedule(&[detail, clear]), [(3, 2)]);
    }

    #[test]
    fn snapshot_depth_covers_fractional_lod_and_fits_tiny_drawables() {
        let lens = circle(48., 48.);
        for (frost, expected) in [(1., 2), (2., 2), (2.01, 3), (4., 3), (4.01, 4), (8.01, 5)] {
            for size in [[1, 1], [3, 2], [4, 7], [8, 1], [1920, 1080]] {
                let input = Lens { frost, ..lens };
                let pass = plan(size, [input].into_iter()).next().unwrap();
                let limit = size[0].max(size[1]).ilog2() + 1;
                assert_eq!(pass.mip_levels, expected.min(limit), "{frost:?}, {size:?}");
            }
        }
    }

    #[test]
    fn radial_reads_only_relax_ordinary_regular_circles() {
        let viewport = [1920, 1080];
        let a = circle(520., 324.);
        let b = circle(632., 324.);
        let passes = |a, b, circular| {
            plan_tagged(viewport, [(a, circular), (b, circular)].into_iter()).count()
        };
        assert_eq!(passes(a, b, true), 1);
        assert_eq!(passes(a, b, false), 2); // continuous corner or sheet
        assert_eq!(passes(a, circle(520., 436.), true), 2); // odd mip height
        for other in [
            Lens { flags: 2, ..a },
            Lens {
                strength: 0.499,
                ..a
            },
            Lens {
                inactive: true,
                ..a
            },
            Lens {
                contrast: true,
                ..a
            },
            Lens { single: false, ..a },
            Lens { shadow: true, ..a },
            Lens { bend: 47., ..a },
            Lens { radius: 47., ..a },
            Lens {
                bounds: [520., 324., 96., 95.],
                ..a
            },
        ] {
            assert_eq!(passes(other, b, true), 2);
            assert_eq!(passes(b, other, true), 2);
        }
        // A later independent circle must not overtake a blocked neighbor.
        let barrier = circle(570., 324.);
        let masks: Vec<_> = plan_tagged(viewport, [a, barrier, b].into_iter().map(|l| (l, true)))
            .map(|pass| pass.mask)
            .collect();
        assert_eq!(masks, [1, 2, 4]);
    }

    #[test]
    fn moving_circle_strips_respect_the_direction_of_the_dependency() {
        for (viewport, scale, pixels) in [([960, 540], 1., 117376), ([1920, 1080], 2., 467712)] {
            let schedule = |dx: f32, reverse: bool| {
                let grid = (0..24).map(|i| {
                    let i = if reverse { 23 - i } else { i };
                    let x = (260. + (i % 8) as f32 * 56. + dx) * scale;
                    let y = (162. + (i / 8) as f32 * 84.) * scale;
                    (
                        Lens {
                            bounds: [x, y, 48. * scale, 48. * scale],
                            radius: 24. * scale,
                            scale,
                            frost: 8. * scale,
                            bend: 45. * scale,
                            ..circle(x, y)
                        },
                        true,
                    )
                });
                plan_tagged(viewport, grid).collect::<Vec<_>>()
            };
            for reverse in [false, true] {
                let passes = schedule(0., reverse);
                assert_eq!(passes.len(), 1);
                assert_eq!(passes[0].mask, 0xffffff);
                assert_eq!(area(passes[0].blit), pixels);
                assert_eq!(passes[0].mip_levels, if scale == 1. { 4 } else { 5 });
            }
            // At this phase the last affected column stops exactly at
            // the next read. A quarter device pixel restores the hazard.
            for reverse in [false, true] {
                let direction = if reverse { -1. } else { 1. };
                assert_eq!(schedule(4., reverse).len(), 1);
                assert_eq!(schedule(4. + direction * 0.25 / scale, reverse).len(), 8);
            }
            // Shift the 8 pt gaps across the coarsest mip grid. On one
            // side each circle needs the original background. On the
            // other side it must sample the previous circle's output.
            for (dx, reverse) in [(2., false), (6., true)] {
                assert_eq!(schedule(dx, reverse).len(), 1);
                assert_eq!(schedule(dx, !reverse).len(), 8);
            }
        }
    }

    #[test]
    fn radial_reads_keep_the_coarse_filter_halo_on_odd_axes() {
        let lens = Lens {
            bounds: [390., 243., 72., 72.],
            scale: 1.5,
            radius: 36.,
            frost: 12.,
            ..circle(390., 243.)
        };
        let viewport = [1440, 810];
        let mut bounds = lens.footprint(viewport, false);
        assert!(radial_read(lens, viewport, &mut bounds));
        // 810 becomes 50 at LOD 4. Retain at least the original 48 px
        // filter allowance beyond the furthest tap center.
        assert!(bounds.read[1] <= 279. - 0.60 * 36. - 12. - 48.);
        assert!(bounds.read[3] >= 279. + 0.60 * 36. + 12. + 48.);
        let count = |offset: f32| {
            let lower = Lens {
                bounds: [390., 243. + offset, 72., 72.],
                ..lens
            };
            plan_tagged(viewport, [(lens, true), (lower, true)].into_iter()).count()
        };
        assert_eq!(count(116.), 2);
        assert_eq!(count(126.), 1);
    }

    #[test]
    fn radial_trim_preserves_other_profiles_and_clips_at_viewport_edges() {
        for viewport in [[1920, 1080], [1918, 1078], [256, 256], [128, 128]] {
            let left = circle(0., 0.);
            let right = circle(viewport[0] as f32 - 96., viewport[1] as f32 - 96.);
            for lens in [left, right] {
                let input = lens.footprint(viewport, false);
                let pass = plan_tagged(viewport, [(lens, true)].into_iter())
                    .next()
                    .unwrap();
                assert_eq!(pass.copy, input.copy);
                assert_eq!(union(input.blit, pass.blit), input.blit);
                assert!(area(pass.blit) > 0);
                if viewport[0] < 256 {
                    assert_eq!(pass.blit, input.blit);
                }
                let regular = plan(viewport, [lens].into_iter()).next().unwrap();
                assert_eq!(regular.blit, input.blit);
            }
            // A mixed pass must still include every non-radial read.
            let raw = right.footprint(viewport, false);
            for pass in plan_tagged(viewport, [(left, true), (right, false)].into_iter()) {
                if pass.mask & 2 != 0 {
                    assert_eq!(union(pass.blit, raw.blit), pass.blit);
                }
            }
        }
    }

    #[test]
    fn independent_circle_rows_share_only_touching_strips() {
        let viewport = [3840, 2160];
        let grid = |step| {
            (0..16)
                .map(move |i| circle(1528. + (i % 8) as f32 * 112., 864. + (i / 8) as f32 * step))
        };
        let strips = |step| plan_tagged(viewport, grid(step).map(|lens| (lens, true)));
        let mut joined = strips(168.);
        let pass = joined.next().unwrap();
        assert_eq!(pass.mask, 0xffff);
        assert!(joined.next().is_none());
        assert_eq!(
            strips(256.).map(|p| p.mask).collect::<Vec<_>>(),
            [0xff, 0xff00]
        );
        assert!(plan(viewport, grid(168.)).count() > 1);
    }

    #[test]
    fn aligned_radial_reads_cover_every_tap_including_fractional_phases() {
        let viewport = [1920, 1088];
        for frost in [0., 2.5, 8., 8.25, 16., 20.] {
            for radius in [4., 13.5, 24., 48., 80., 104.] {
                for phase in 0..64 {
                    let x = 320. + phase as f32 / 4.;
                    let lens = Lens {
                        bounds: [x, x, 2. * radius, 2. * radius],
                        radius,
                        frost,
                        bend: radius,
                        ..circle(x, x)
                    };
                    let mut input = lens.footprint(viewport, false);
                    assert!(radial_read(lens, viewport, &mut input));
                    let [lo, _, hi, _] = input.read;
                    let blit = radial_blit(&input);
                    assert_eq!(union(input.blit, blit), input.blit);
                    assert!(blit[0] as f32 <= lo && (blit[0] + blit[2]) as f32 >= hi);
                    let pitch = (1 << (input.mip_levels - 1)) as f32;
                    for depth in 0..=256 {
                        let d = depth as f32 / 256.;
                        let distance = radius * (1. - (d * (2. - d)).sqrt());
                        let ray = radius * (1. - 0.55 * d) - distance;
                        for side in [-1., 1.] {
                            let at = x + radius + side * (ray + lens.frost);
                            let first = (at / pitch - 0.5).floor() * pitch;
                            assert!(lo <= first && first + 2. * pitch <= hi);
                        }
                    }
                }
            }
        }
    }

    #[test]
    fn frame_study_keeps_neighbors_in_order_and_shares_across_rows() {
        for viewport in [[1920, 1080], [1918, 1078], [3840, 2160], [3838, 2158]] {
            let grid = (0..24).map(|i| {
                circle(
                    viewport[0] as f32 / 2. - 440. + (i % 8) as f32 * 112.,
                    viewport[1] as f32 / 2. - 216. + (i / 8) as f32 * 168.,
                )
            });
            let passes: Vec<_> = plan(viewport, grid).collect();
            assert_eq!(passes.len(), 8);
            for (col, pass) in passes.iter().enumerate() {
                assert_eq!(pass.indices().collect::<Vec<_>>(), [col, col + 8, col + 16]);
                assert_eq!(union(pass.copy, pass.blit), pass.copy);
                match viewport[0] {
                    3840 => assert!(area(pass.blit) < area(pass.copy)),
                    1920 => {
                        assert_eq!(pass.copy[3], 1080);
                        assert_eq!([pass.blit[1], pass.blit[3]], [256, 576]);
                    }
                    _ => {
                        assert_eq!(pass.copy, [0, 0, viewport[0], viewport[1]]);
                        assert!(pass.blit[2] <= 256 && pass.blit[3] <= 592);
                    }
                }
            }
        }
    }

    #[test]
    fn transfer_covers_every_read_and_stays_inside_the_texture() {
        // Compare each source interval with the ray and filter bounds at
        // every mip phase, including very small targets and clipped edges.
        for extent in (241..=272).chain(1072..=1088) {
            for frost in [0., 1.5, 3., 6., 12., 60.] {
                for x in [-80.5, 0., 114.25, extent as f32 - 15.5] {
                    for flags in [0, 2, 3] {
                        let lens = Lens {
                            frost,
                            flags,
                            ..circle(x, x)
                        };
                        let f = lens.footprint([extent; 2], false);
                        assert_eq!(union(f.copy, f.blit), f.copy);
                        let [left, top, width, height] = f.blit;
                        assert_eq!((left, width), (top, height));
                        assert!(width > 0 && left + width <= extent);
                        let block = 1 << lens.sampled_mip();
                        let texels = extent / block;
                        if flags == 3 || texels < 16 {
                            assert_eq!(f.copy, f.blit);
                            continue;
                        }
                        let rays = if flags == 0 {
                            3. + frost.max(8.)
                        } else {
                            91. + (1.5 * frost).max(8.)
                        };
                        if extent % block == 0 {
                            // Enumerate each possible bilinear neighbor at every
                            // sampled level, independently of the blit formula.
                            for mip in 0..=lens.sampled_mip() {
                                let step = 1 << mip;
                                for coordinate in [x - rays, x + 96. + rays] {
                                    let first = (coordinate / step as f32 - 0.5).floor() as i32;
                                    for index in [first, first + 1] {
                                        let index =
                                            index.clamp(0, (extent / step) as i32 - 1) as u32;
                                        assert!(left <= index * step);
                                        assert!(left + width >= (index + 1) * step);
                                    }
                                }
                            }
                            continue;
                        }
                        let reach = rays + 3. * extent as f32 / texels as f32 - 2.;
                        assert!(left == 0 || left as f32 <= x - reach);
                        assert!(left + width == extent || (left + width) as f32 >= x + 96. + reach);
                    }
                }
            }
        }
    }

    #[test]
    fn cannot_overtake_a_pending_reflection_or_shadow() {
        let viewport = [1920, 1080];
        let a = circle(400., 100.);
        let b = circle(400., 268.);
        let mut reflective = b;
        reflective.flags = 2;
        let shadow = Lens {
            shadow: true,
            single: false,
            ..b
        };
        for barrier in [
            reflective,
            shadow,
            Lens {
                inactive: true,
                ..b
            },
            Lens { bend: -40., ..b },
        ] {
            // Only the first and third circles can share, but the second
            // must sample the first and be sampled by the third.
            for run in [[a, barrier, b], [b, barrier, a]] {
                let masks: Vec<_> = plan(viewport, run.into_iter()).map(|p| p.mask).collect();
                assert_eq!(masks, [1, 2, 4]);
            }
        }
    }

    #[test]
    fn unaligned_snapshots_share_only_independent_reads() {
        // Cover every combination of low bits, including odd intermediate
        // mip sizes. Preserve full extents and order on adjacent reads.
        for w in 1905..1920 {
            for h in 1073..1088 {
                let a = circle(400.5, 100.25);
                let b = circle(400.5, 268.25);
                let pass = plan([w, h], [a, b].into_iter()).next().unwrap();
                assert_eq!(
                    (pass.mask, pass.copy, pass.mip_levels),
                    (3, [0, 0, w, h], 5)
                );
                for neighbor in [circle(512., 100.), circle(400., 264.), circle(400., 170.)] {
                    for pair in [[neighbor, a], [a, neighbor]] {
                        let order: Vec<_> =
                            plan([w, h], pair.into_iter()).map(|p| p.mask).collect();
                        assert_eq!(order, [1, 2]);
                    }
                }
            }
        }
    }

    #[test]
    fn unaligned_read_uses_rounded_mip_pitch_and_keeps_tiny_axes_conservative() {
        let pair = [circle(60., 24.), circle(60., 190.5)];
        // 271 rows become 16 at LOD 4. At 16.94 px per texel the
        // filter reaches into the first lens, unlike a fixed 48 px halo.
        for h in [255, 271] {
            assert_eq!(plan([959, h], pair.into_iter()).count(), 2);
        }
        assert_eq!(plan([959, 719], pair.into_iter()).count(), 1);
    }

    #[test]
    fn full_window_keeps_every_draw_once_and_bounds_the_copy_cost() {
        let viewport = [3840, 2160];
        let inputs = std::array::from_fn::<_, WINDOW, _>(|i| {
            let mut lens = circle((i % 4) as f32 * 640. + 16.5, (i / 4) as f32 * 176. + 32.25);
            if i % 7 == 0 {
                lens.flags = 2;
            }
            lens
        });
        let mut drawn = 0;
        for pass in plan(viewport, inputs.into_iter()) {
            assert_eq!(pass.mask & drawn, 0);
            drawn |= pass.mask;
            let mut cost = 0;
            for i in pass.indices() {
                let copy = inputs[i].footprint(viewport, false).copy;
                assert_eq!(union(pass.copy, copy), pass.copy);
                cost += area(copy);
            }
            assert!(area(pass.copy) <= cost);
        }
        assert_eq!(drawn, u32::MAX);
    }
}
