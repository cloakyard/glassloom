// Installed into the pinned gpui_renderer_wgpu by scripts/prepare-linux.
use gpui::GlassBackdrop;
use wgpu::{self as gpu, util::DeviceExt};

mod sampling {
    include!("glass_sampling.rs");
}

const MAX_LEVELS: usize = sampling::MAX_MIP as usize + 1;

#[derive(Clone, Copy, Default)]
struct Region {
    x: u32,
    y: u32,
    right: u32,
    bottom: u32,
}

impl Region {
    fn paint(lens: &GlassBackdrop, texture: &gpu::Texture) -> Option<Self> {
        let paint = lens.bounds.dilate(gpui::ScaledPixels(paint_outset(lens)));
        let rect = paint.intersect(&lens.content_mask.bounds);
        let x = rect.origin.x.0.floor().max(0.) as u32;
        let y = rect.origin.y.0.floor().max(0.) as u32;
        let right = (rect.right().0.ceil() as u32).min(texture.width());
        let bottom = (rect.bottom().0.ceil() as u32).min(texture.height());
        (x < right && y < bottom).then_some(Self {
            x,
            y,
            right,
            bottom,
        })
    }

    fn pixels(self) -> u64 {
        u64::from(self.right - self.x) * u64::from(self.bottom - self.y)
    }

    fn union(self, other: Self) -> Self {
        Self {
            x: self.x.min(other.x),
            y: self.y.min(other.y),
            right: self.right.max(other.right),
            bottom: self.bottom.max(other.bottom),
        }
    }

    fn intersection(self, other: Self) -> Option<Self> {
        let x = self.x.max(other.x);
        let y = self.y.max(other.y);
        let right = self.right.min(other.right);
        let bottom = self.bottom.min(other.bottom);
        (x < right && y < bottom).then_some(Self {
            x,
            y,
            right,
            bottom,
        })
    }

    // At a 2:1 reduction child i samples parents 2i and 2i+1. An odd
    // source extent shifts the center forward by less than one parent
    // pixel, so include 2i+2 as well. Invert that span for [x, right).
    fn downsample(self) -> Self {
        Self {
            x: self.x.saturating_sub(1) / 2,
            y: self.y.saturating_sub(1) / 2,
            right: self.right.div_ceil(2),
            bottom: self.bottom.div_ceil(2),
        }
    }

    fn scissor(self, pass: &mut gpu::RenderPass<'_>) {
        pass.set_scissor_rect(self.x, self.y, self.right - self.x, self.bottom - self.y);
    }
}

// The keyline and exterior group shadow are absent on diffuse and
// high-contrast glass. Copy and rasterize the same extent as Metal.
fn paint_outset(lens: &GlassBackdrop) -> f32 {
    if lens.inactive
        || lens.increased_contrast
        || !(lens.members > 1 || lens.button || lens.spacing < 0.)
    {
        return 0.;
    }
    lens.scale
        .ceil()
        .max(lens.group_edge.shadow_outset(lens.scale))
}

fn full_regions(w: u32, h: u32) -> [Region; MAX_LEVELS] {
    std::array::from_fn(|i| Region {
        x: 0,
        y: 0,
        right: (w >> i).max(1),
        bottom: (h >> i).max(1),
    })
}

// Keep texture dimensions and sampling coordinates unchanged. Only update
// the parts of each level that can contribute to this lens. The entire
// lens matters even under a narrow clip: button contrast samples its center
// and both arms. See the tap positions in glass.wgsl.
fn backdrop_regions(
    lens: sampling::Lens,
    width: u32,
    height: u32,
    last: usize,
) -> [Region; MAX_LEVELS] {
    if lens.transposed_button() {
        return full_regions(width, height);
    }
    let pad = lens.snapshot_padding().unwrap_or_else(|| {
        sampling::general_padding(lens.scale, lens.bend, lens.frost, lens.edge())
    });
    let mut regions = [Region::default(); MAX_LEVELS];
    let extent = |n: u32, level: usize| (n >> level).max(1u32);
    let axis = |lo: f32, hi: f32, n: u32| {
        let coarse = extent(n, last);
        let scale = coarse as f64 / n as f64;
        // Include both texels of the coarsest bilinear footprint.
        let a = ((f64::from(lo - pad) * scale).floor() - 1.) as u32;
        let b = ((f64::from(hi + pad) * scale).ceil() + 1.) as u32;
        (a.min(coarse), b.min(coarse))
    };
    let [left, top, w, h] = lens.bounds;
    let (x, right) = axis(left, left + w, width);
    let (y, bottom) = axis(top, top + h, height);
    regions[last] = Region {
        x,
        y,
        right,
        bottom,
    };
    // A destination texel samples its center via normalized UVs. Project
    // the edges outward at each step, including for odd sizes and 1 px axes.
    for level in (0..last).rev() {
        let child = regions[level + 1];
        let source = |a: u32, b: u32, n: u32| {
            let src = u64::from(extent(n, level));
            let dst = u64::from(extent(n, level + 1));
            (
                (u64::from(a) * src / dst) as u32,
                (u64::from(b) * src).div_ceil(dst) as u32,
            )
        };
        let (x, right) = source(child.x, child.right, width);
        let (y, bottom) = source(child.y, child.bottom, height);
        regions[level] = Region {
            x,
            y,
            right,
            bottom,
        };
    }
    regions
}

fn material(lens: &GlassBackdrop) -> [f32; 28] {
    let bounds = lens.bounds;
    let half = [bounds.size.width.0 * 0.5, bounds.size.height.0 * 0.5];
    let [falloff, filtering] = lens.group_edge.normalized();
    let mut params = [
        bounds.origin.x.0 + half[0],
        bounds.origin.y.0 + half[1],
        half[0],
        half[1],
        lens.radius,
        lens.scale,
        lens.bend,
        lens.frost,
        lens.strength,
        if lens.dark { 1. } else { 0. },
        if lens.inactive { 1. } else { 0. },
        f32::from(lens.increased_contrast),
        lens.brightness,
        lens.center_offset,
        lens.spacing,
        f32::from(lens.members),
        lens.diameters[0],
        lens.diameters[1],
        lens.diameters[2],
        f32::from(u8::from(lens.vertical) | (u8::from(lens.button) << 1)),
        f32::from(lens.group_edge.diffusion) / 255.,
        lens.finish.rim_width,
        lens.finish.highlight,
        lens.finish.halo,
        lens.finish.saturation,
        falloff,
        filtering,
        lens.group_edge.shadow_strength(),
    ];
    if lens.shape_flags != 0 {
        sampling::Lens::apply_shape(&mut params, lens.shape_flags, lens.shape_radii);
    }
    params
}

type PipelineSlot = std::sync::Arc<std::sync::OnceLock<gpu::RenderPipeline>>;

// A late request and completion of the switch draw can arrive in either order.
// Decide who submits the surface draw under a short lock, never hold it over GPU work.
#[derive(Default)]
enum SurfaceWork {
    #[default]
    Idle,
    WaitingForLift,
    Queued,
    Claimed,
}

#[derive(Default)]
struct SurfaceSlot {
    pipeline: std::sync::OnceLock<gpu::RenderPipeline>,
    work: std::sync::Mutex<SurfaceWork>,
    // Only the presentation thread reads or changes this hint. It keeps
    // ordinary frames off the mutex once the next frame has arrived.
    tint_pending: std::sync::atomic::AtomicBool,
    first_tint: std::sync::Mutex<Option<std::time::Instant>>,
    presented: std::sync::Condvar,
}

impl SurfaceSlot {
    // Compiling on llvmpipe's first private submit can stall acquisition
    // and submission of a pending cancel or strength change. Give the next
    // live frame priority for at most two 60 Hz intervals after the tint.
    fn presented(&self, tint: bool) {
        use std::sync::atomic::Ordering::Relaxed;
        if !tint && !self.tint_pending.load(Relaxed) {
            return;
        }
        let mut start = self.first_tint.lock().unwrap();
        self.tint_pending.store(tint, Relaxed);
        if tint {
            start.get_or_insert_with(std::time::Instant::now);
        } else if start.take().is_some() {
            self.presented.notify_one();
        }
    }

    fn yield_to_input(&self) {
        let start = self.first_tint.lock().unwrap();
        let Some(remaining) = start.and_then(|t| {
            std::time::Duration::from_nanos(1_000_000_000 / 30).checked_sub(t.elapsed())
        }) else {
            return;
        };
        #[cfg(debug_assertions)]
        let timing = preparation_timing::interrupt();
        // Only the private worker waits, never the live encoder. Drop
        // the guard before submission, including after a timeout.
        drop(
            self.presented
                .wait_timeout_while(start, remaining, |t| t.is_some())
                .unwrap(),
        );
        #[cfg(debug_assertions)]
        preparation_timing::end("yield", timing);
    }

    fn request(&self) -> bool {
        if self.pipeline.get().is_some() {
            return false;
        }
        let mut work = self.work.lock().unwrap();
        match *work {
            SurfaceWork::Idle => {
                *work = SurfaceWork::Claimed;
                true
            }
            SurfaceWork::WaitingForLift => {
                *work = SurfaceWork::Queued;
                false
            }
            SurfaceWork::Queued | SurfaceWork::Claimed => false,
        }
    }

    fn finish_lift(&self) -> bool {
        let mut work = self.work.lock().unwrap();
        match *work {
            SurfaceWork::WaitingForLift => {
                *work = SurfaceWork::Idle;
                false
            }
            SurfaceWork::Queued => {
                *work = SurfaceWork::Claimed;
                self.pipeline.get().is_none()
            }
            SurfaceWork::Idle | SurfaceWork::Claimed => false,
        }
    }
}

/// A live target can take the pipeline slots before either private draw
/// finishes. Workers never hold a window or its live textures.
pub(crate) struct Warmup {
    format: gpu::TextureFormat,
    software: bool,
    lifted: Option<PipelineSlot>,
    surface: Option<std::sync::Arc<SurfaceSlot>>,
    prepared: std::sync::OnceLock<GlassTarget>,
}

impl Warmup {
    pub(crate) fn presented(
        pending: Option<&Self>,
        live: Option<&GlassTarget>,
        request: Option<gpui::GlassPreparation>,
    ) {
        // The first live backdrop consumes the pending worker. The shared
        // slot also follows a later surface request after a switch lift.
        if let Some(slot) = live
            .and_then(|target| target.ordinary.as_ref())
            .or_else(|| pending.and_then(|pending| pending.surface.as_ref()))
        {
            slot.presented(
                request.is_some_and(|kind| kind.contains(gpui::GlassPreparation::REVEAL)),
            );
        }
    }

    pub(crate) fn new(
        format: gpu::TextureFormat,
        software: bool,
        kinds: gpui::GlassPreparation,
    ) -> Self {
        let lift = kinds.contains(gpui::GlassPreparation::LIFTED);
        let surface = software.then(|| {
            let work = if !lift {
                SurfaceWork::Claimed
            } else if kinds.contains(gpui::GlassPreparation::SURFACE) {
                SurfaceWork::Queued
            } else {
                SurfaceWork::WaitingForLift
            };
            std::sync::Arc::new(SurfaceSlot {
                work: std::sync::Mutex::new(work),
                ..Default::default()
            })
        });
        Self {
            format,
            software,
            lifted: (software && lift).then(PipelineSlot::default),
            surface,
            prepared: Default::default(),
        }
    }

    /// Ordinary and general shaders already support a switch. Only a window
    /// that prepared just the lifted variant can need another pipeline.
    pub(crate) fn additional_surface(
        format: gpu::TextureFormat,
        pending: Option<&Self>,
        live: Option<&GlassTarget>,
    ) -> Option<Self> {
        let slot = if let Some(target) = live {
            if target.format != format || target.lens.get().is_some() {
                return None;
            }
            target.ordinary.as_ref()?
        } else {
            pending.filter(|p| p.format == format)?.surface.as_ref()?
        };
        slot.request().then(|| Self {
            format,
            software: true,
            lifted: None,
            surface: Some(slot.clone()),
            prepared: Default::default(),
        })
    }

    pub(crate) fn share_pipelines(&self, target: &mut GlassTarget) {
        if self.format != target.format {
            return;
        }
        if let Some(slot) = &self.lifted {
            target.lifted = Some(slot.clone());
        }
        if let (Some(slot), Some(ordinary)) = (&self.surface, &mut target.ordinary) {
            *ordinary = slot.clone();
        }
    }

    pub(crate) fn ready(&self) -> Option<&GlassTarget> {
        self.prepared.get()
    }

    pub(crate) fn prepare(&self, device: &gpu::Device, queue: &gpu::Queue) -> &GlassTarget {
        self.prepared.get_or_init(|| {
            let mut target =
                GlassTarget::new(device, (16, 16), self.format, false, self.software, None);
            self.share_pipelines(&mut target);
            if let Some(slot) = &self.lifted {
                slot.get_or_init(|| {
                    let (shared, _) = include_str!("glass.wgsl")
                        .split_once("@fragment fn fragment(")
                        .expect("glass fragment entry point");
                    let source = [shared, include_str!("lifted.wgsl")].concat();
                    lens_pipeline(device, self.format, &source, false)
                });
            }
            // Hardware uses the general shader. Only software has two variants.
            target.submit_probe(device, queue, self.lifted.is_some() || !self.software);
            target
        })
    }

    pub(crate) fn prepare_remaining(&self, device: &gpu::Device, queue: &gpu::Queue) -> bool {
        if self.lifted.is_some()
            && let Some(target) = self.ready()
            && let Some(slot) = &self.surface
            && slot.finish_lift()
        {
            target.submit_probe(device, queue, false);
            return true;
        }
        false
    }
}

// Queue writes run before the next submission. Every draw in that
// submission needs a distinct uniform range, even across paint boundaries.
const PAGE_SLOTS: usize = 32;
const MATERIAL_BYTES: usize = std::mem::size_of::<[f32; 28]>();

#[derive(Clone, Copy, Default)]
struct Footprint {
    regions: [Region; MAX_LEVELS],
    levels: usize,
}

impl Footprint {
    fn new(params: &[f32; 28], extent: (u32, u32)) -> Self {
        let mut lens = sampling::Lens::from(params);
        // At Regular strength group_weight is exactly one. For equal
        // members the group ray in glass.wgsl starts at 1.07 radii per
        // 45 pt of bend and can only shorten towards the center. The
        // reflection goes at most 0.70 radii outwards. Account for the
        // exterior paint here and leave the blur margin to general_padding.
        // Only this copy of the sampling bounds changes, never the uniforms.
        if !lens.inactive
            && !lens.contrast
            && lens.strength == 0.5
            && lens.flags & 2 == 0
            && params[15] > 1.
            && params[16..19] == [0.; 3]
            && lens.scale > 0.
            && lens.radius > 0.
            && lens.bend > 0.
        {
            let inward = lens.bend * (1.07 * lens.radius / (45. * lens.scale));
            let reflection = 0.70 * lens.radius;
            lens.bend = lens.bend.min(inward.max(reflection) + lens.edge());
        }
        Self::from_lens(lens, extent)
    }

    fn from_lens(lens: sampling::Lens, (width, height): (u32, u32)) -> Self {
        let last = lens.sampled_mip().min(width.max(height).ilog2()) as usize;
        Self {
            regions: backdrop_regions(lens, width, height, last),
            levels: last + 1,
        }
    }

    fn regions(&self) -> &[Region] {
        &self.regions[..self.levels]
    }

    // Read two adjacent footprints up front, then refresh only pixels
    // the first draw can change under the second. Reject a union that
    // would increase work at any level, including the repair itself.
    fn share(&mut self, write: Region, next: &mut Self) {
        if self.levels != next.levels || self.regions[0].intersection(next.regions[0]).is_none() {
            return;
        }
        let mut joined = *self;
        let mut repair = Self::default();
        let mut changed = Some(write);
        for i in 0..self.levels {
            let a = self.regions[i];
            let b = next.regions[i];
            let combined = a.union(b);
            let mut cost = combined.pixels();
            if let Some(patch) = changed.and_then(|r| r.intersection(b)) {
                cost += patch.pixels();
                repair.regions[i] = patch;
                repair.levels += 1;
                changed = Some(patch.downsample());
            } else {
                changed = None;
            }
            if cost > a.pixels() + b.pixels() {
                return;
            }
            joined.regions[i] = combined;
        }
        *self = joined;
        *next = repair;
    }
}

#[derive(Clone, Copy)]
struct GlassDraw<'a> {
    read: Footprint,
    write: Region,
    opacity: f32,
    pipeline: &'a gpu::RenderPipeline,
    binding: &'a gpu::BindGroup,
}

// Work backwards so each decision includes any later reads already
// brought forward. Keep strict scene order. Even distant lenses can
// share render passes, with separate copies and separate mip scissors.
fn schedule(draws: &mut [GlassDraw<'_>], emit: &mut impl FnMut(&[GlassDraw<'_>])) {
    for i in (1..draws.len()).rev() {
        let (before, after) = draws.split_at_mut(i);
        let prev = &mut before[i - 1];
        prev.read.share(prev.write, &mut after[0].read);
    }
    let mut start = 0;
    for i in 1..draws.len() {
        if let Some(read) = draws[i].read.regions().first()
            && draws[start..i]
                .iter()
                .any(|d| d.write.intersection(*read).is_some())
        {
            emit(&draws[start..i]);
            start = i;
        }
    }
    emit(&draws[start..]);
}

struct MaterialPage {
    buffer: gpu::Buffer,
    stride: usize,
    bytes: Vec<u8>,
    footprints: Vec<Footprint>,
    bindings: Vec<Option<(gpu::RenderPipeline, gpu::BindGroup)>>,
}

impl MaterialPage {
    fn new(device: &gpu::Device) -> Self {
        let alignment = device.limits().min_uniform_buffer_offset_alignment as usize;
        let stride = MATERIAL_BYTES.next_multiple_of(alignment);
        let size = stride * PAGE_SLOTS;
        Self {
            buffer: device.create_buffer(&gpu::BufferDescriptor {
                label: Some("glass materials"),
                size: size as u64,
                usage: gpu::BufferUsages::UNIFORM | gpu::BufferUsages::COPY_DST,
                mapped_at_creation: false,
            }),
            stride,
            bytes: vec![0; size],
            footprints: Vec::with_capacity(PAGE_SLOTS),
            bindings: vec![None; PAGE_SLOTS],
        }
    }
}

// Bind groups reference their texture views. Drop the whole chain together
// when a window changes size or the last glass surface disappears.
struct Snapshot {
    texture: gpu::Texture,
    view: gpu::TextureView,
    mips: Vec<(gpu::BindGroup, gpu::TextureView)>,
}

pub(crate) struct GlassTarget {
    pub(crate) format: gpu::TextureFormat,
    // Never retain a surface view across frames. Only the fallback owns a scene.
    intermediate: Option<(gpu::TextureView, gpu::BindGroup)>,
    snapshot: Option<Snapshot>,
    materials: Vec<MaterialPage>,
    sampler: gpu::Sampler,
    copy: gpu::RenderPipeline,
    // Software renderers prepare the requested single-lens variant. Keep
    // the general pipeline lazy and share compiled pipelines across resizes.
    lens: PipelineSlot,
    lifted: Option<PipelineSlot>,
    ordinary: Option<std::sync::Arc<SurfaceSlot>>,
}

fn pipeline(
    device: &gpu::Device,
    name: &str,
    source: &str,
    format: gpu::TextureFormat,
    blend: Option<gpu::BlendState>,
    constants: &[(&str, f64)],
) -> gpu::RenderPipeline {
    let shader = device.create_shader_module(gpu::ShaderModuleDescriptor {
        label: Some(name),
        source: gpu::ShaderSource::Wgsl(source.into()),
    });
    device.create_render_pipeline(&gpu::RenderPipelineDescriptor {
        label: Some(name),
        layout: None,
        vertex: gpu::VertexState {
            module: &shader,
            entry_point: Some("vertex"),
            buffers: &[],
            compilation_options: Default::default(),
        },
        fragment: Some(gpu::FragmentState {
            module: &shader,
            entry_point: Some("fragment"),
            targets: &[Some(gpu::ColorTargetState {
                format,
                blend,
                write_mask: gpu::ColorWrites::ALL,
            })],
            compilation_options: gpu::PipelineCompilationOptions {
                constants,
                ..Default::default()
            },
        }),
        primitive: Default::default(),
        depth_stencil: None,
        multisample: Default::default(),
        multiview_mask: None,
        cache: None,
    })
}

fn group(
    device: &gpu::Device,
    pipeline: &gpu::RenderPipeline,
    view: &gpu::TextureView,
    sampler: &gpu::Sampler,
    material: Option<gpu::BufferBinding<'_>>,
) -> gpu::BindGroup {
    let mut entries = vec![
        gpu::BindGroupEntry {
            binding: 0,
            resource: gpu::BindingResource::TextureView(view),
        },
        gpu::BindGroupEntry {
            binding: 1,
            resource: gpu::BindingResource::Sampler(sampler),
        },
    ];
    if let Some(buffer) = material {
        entries.push(gpu::BindGroupEntry {
            binding: 2,
            resource: gpu::BindingResource::Buffer(buffer),
        });
    }
    device.create_bind_group(&gpu::BindGroupDescriptor {
        label: Some("glass input"),
        layout: &pipeline.get_bind_group_layout(0),
        entries: &entries,
    })
}

fn pass<'a>(
    encoder: &'a mut gpu::CommandEncoder,
    view: &gpu::TextureView,
    load: gpu::LoadOp<gpu::Color>,
) -> gpu::RenderPass<'a> {
    encoder.begin_render_pass(&gpu::RenderPassDescriptor {
        label: Some("glass composite"),
        color_attachments: &[Some(gpu::RenderPassColorAttachment {
            view,
            depth_slice: None,
            resolve_target: None,
            ops: gpu::Operations {
                load,
                store: gpu::StoreOp::Store,
            },
        })],
        ..Default::default()
    })
}

// The replay process brackets input with the same system clock. Keep
// wall-clock correlation separate from the existing monotonic durations.
#[cfg(debug_assertions)]
pub(crate) mod preparation_timing {
    use std::sync::OnceLock;
    use std::time::{SystemTime, UNIX_EPOCH};

    pub(crate) fn enabled() -> bool {
        static ENABLED: OnceLock<bool> = OnceLock::new();
        *ENABLED.get_or_init(|| std::env::var_os("GLASS_PREPARATION_TIMING").is_some())
    }

    pub(crate) fn interrupt_enabled() -> bool {
        static INTERRUPT: OnceLock<bool> = OnceLock::new();
        *INTERRUPT.get_or_init(|| enabled() && std::env::var_os("GLASS_CLEAR_INTERRUPT").is_some())
    }

    pub(crate) fn interrupt() -> Option<SystemTime> {
        interrupt_enabled().then(SystemTime::now)
    }

    pub(crate) fn start() -> Option<SystemTime> {
        enabled().then(SystemTime::now)
    }

    pub(crate) fn end(label: &str, start: Option<SystemTime>) {
        if let Some(start) = start {
            let end = SystemTime::now();
            let micros = |t: SystemTime| t.duration_since(UNIX_EPOCH).unwrap().as_micros();
            eprintln!("preparation {label}_us={}..{}", micros(start), micros(end));
        }
    }
}

fn surface_shader(ordinary: bool) -> &'static str {
    const FULL: &str = include_str!("glass.wgsl");
    if !ordinary {
        return FULL;
    }
    // Compare both sources in the same debug executable, with the same
    // ordinary_surface override, worker and live draw.
    #[cfg(debug_assertions)]
    if preparation_timing::enabled() {
        if std::env::var_os("GLASS_PREPARATION_FULL_SOURCE").is_some() {
            eprintln!("preparation source=full");
            return FULL;
        }
        eprintln!("preparation source=ordinary");
    }
    include_str!("ordinary.wgsl")
}

fn lens_pipeline(
    device: &gpu::Device,
    format: gpu::TextureFormat,
    source: &str,
    ordinary: bool,
) -> gpu::RenderPipeline {
    let alpha = gpu::BlendComponent {
        src_factor: gpu::BlendFactor::Constant,
        dst_factor: gpu::BlendFactor::OneMinusConstant,
        operation: gpu::BlendOperation::Add,
    };
    #[cfg(debug_assertions)]
    let trace = std::env::var_os("GLASS_CLEAR_TIMING").map(|_| std::time::Instant::now());
    #[cfg(debug_assertions)]
    let build = ordinary.then(preparation_timing::start).flatten();
    let pipeline = pipeline(
        device,
        "liquid glass",
        source,
        format,
        Some(gpu::BlendState {
            color: alpha,
            alpha,
        }),
        if ordinary {
            &[("ordinary_surface", 1.)]
        } else {
            &[]
        },
    );
    #[cfg(debug_assertions)]
    preparation_timing::end("build", build);
    #[cfg(debug_assertions)]
    if let Some(start) = trace {
        eprintln!(
            "glass-pipeline ordinary={ordinary} build_us={}",
            start.elapsed().as_micros()
        );
    }
    pipeline
}

fn standalone(lens: &GlassBackdrop) -> bool {
    // The ordinary and lifted variants omit the analytic shape branches.
    lens.shape_flags == 0
        && !lens.button
        && !lens.inactive
        && lens.members <= 1
        && lens.center_offset == 0.
        // A single lens can carry rim dispersion and negative sheet depth.
        && lens.diameters[1] == 0.
        && lens.diameters[2] <= 0.
}

impl GlassTarget {
    pub(crate) fn ordinary_scene(lenses: &[GlassBackdrop]) -> bool {
        lenses.iter().all(standalone)
    }

    // Isolated compilation probes and full-depth reference draws.
    pub(crate) fn new(
        device: &gpu::Device,
        extent: (u32, u32),
        format: gpu::TextureFormat,
        direct: bool,
        allow_ordinary: bool,
        previous: Option<&Self>,
    ) -> Self {
        let mut target = Self::for_format(device, format, allow_ordinary, previous);
        target.ensure_images(device, extent, direct, MAX_LEVELS as u32);
        target
    }

    pub(crate) fn for_format(
        device: &gpu::Device,
        format: gpu::TextureFormat,
        allow_ordinary: bool,
        previous: Option<&Self>,
    ) -> Self {
        let sampler = device.create_sampler(&gpu::SamplerDescriptor {
            mag_filter: gpu::FilterMode::Linear,
            min_filter: gpu::FilterMode::Linear,
            mipmap_filter: gpu::MipmapFilterMode::Linear,
            ..Default::default()
        });
        // The render pipelines depend on format, not resolution or copy strategy.
        let (copy, lens, lifted, ordinary) =
            if let Some(old) = previous.filter(|g| g.format == format) {
                (
                    old.copy.clone(),
                    old.lens.clone(),
                    old.lifted.clone(),
                    old.ordinary
                        .as_ref()
                        .filter(|cell| allow_ordinary || cell.pipeline.get().is_some())
                        .cloned(),
                )
            } else {
                let copy = pipeline(
                    device,
                    "glass mip and present",
                    include_str!("copy.wgsl"),
                    format,
                    None,
                    &[],
                );
                let lens = std::sync::Arc::default();
                (
                    copy,
                    lens,
                    None,
                    allow_ordinary.then(std::sync::Arc::default),
                )
            };
        Self {
            format,
            intermediate: None,
            snapshot: None,
            materials: Vec::new(),
            sampler,
            copy,
            lens,
            lifted,
            ordinary,
        }
    }

    pub(crate) fn release_frame(&mut self) {
        self.materials.clear();
        self.intermediate = None;
        self.snapshot = None;
    }

    fn snapshot(&self) -> &Snapshot {
        self.snapshot.as_ref().expect("glass frame has a backdrop")
    }

    pub(crate) fn matches_extent(&self, (width, height): (u32, u32)) -> bool {
        self.snapshot
            .as_ref()
            .is_some_and(|s| s.texture.width() == width && s.texture.height() == height)
    }

    fn ensure_images(
        &mut self,
        device: &gpu::Device,
        (width, height): (u32, u32),
        direct: bool,
        levels: u32,
    ) {
        let levels = levels.min(width.max(height).ilog2() + 1);
        let same_size = self.matches_extent((width, height));
        if !same_size || self.snapshot().texture.mip_level_count() < levels {
            // Uniform buffers survive resize. Release all bindings, even
            // unused slots, before allocating either replacement image.
            for page in &mut self.materials {
                page.bindings.fill(None);
            }
            self.snapshot = None;
        }
        if !same_size || direct {
            self.intermediate = None;
        }
        if self.snapshot.is_some() && (direct || self.intermediate.is_some()) {
            return;
        }
        let format = self.format;
        let texture = |label, mip_level_count, extra| {
            device.create_texture(&gpu::TextureDescriptor {
                label: Some(label),
                size: gpu::Extent3d {
                    width,
                    height,
                    depth_or_array_layers: 1,
                },
                mip_level_count,
                sample_count: 1,
                dimension: gpu::TextureDimension::D2,
                format,
                usage: gpu::TextureUsages::RENDER_ATTACHMENT
                    | gpu::TextureUsages::TEXTURE_BINDING
                    | extra,
                texture_binding_view_dimension: None,
                view_formats: &[],
            })
        };
        if !direct && self.intermediate.is_none() {
            let color = texture("glass scene", 1, gpu::TextureUsages::COPY_SRC);
            let view = color.create_view(&Default::default());
            let present = group(device, &self.copy, &view, &self.sampler, None);
            self.intermediate = Some((view, present));
        }
        if self.snapshot.is_some() {
            return;
        }
        let texture = texture("glass backdrop", levels, gpu::TextureUsages::COPY_DST);
        let view = texture.create_view(&Default::default());
        let mip = |level| {
            texture.create_view(&gpu::TextureViewDescriptor {
                base_mip_level: level,
                mip_level_count: Some(1),
                ..Default::default()
            })
        };
        let mips = (1..levels)
            .map(|level| {
                (
                    group(device, &self.copy, &mip(level - 1), &self.sampler, None),
                    mip(level),
                )
            })
            .collect();
        self.snapshot = Some(Snapshot {
            texture,
            view,
            mips,
        });
    }

    // Some Vulkan drivers defer compilation to the first actual draw. Use
    // the worker's private 16 px scene (all five mip levels), never a surface.
    fn submit_probe(&self, device: &gpu::Device, queue: &gpu::Queue, lifted: bool) {
        let scene = &self.intermediate.as_ref().unwrap().0;
        let mut encoder = device.create_command_encoder(&Default::default());
        drop(pass(
            &mut encoder,
            scene,
            gpu::LoadOp::Clear(gpu::Color::TRANSPARENT),
        ));
        let bounds = gpui::Bounds::new(
            Default::default(),
            gpui::size(gpui::ScaledPixels(16.), gpui::ScaledPixels(16.)),
        );
        self.draw(
            device,
            &mut encoder,
            scene,
            &GlassBackdrop {
                order: 0,
                bounds,
                content_mask: gpui::ContentMask { bounds },
                viewport: bounds,
                radius: 8.,
                scale: 1.,
                bend: if lifted { -3. } else { 3. },
                // Warm the downsample pipeline too, even when the first
                // visible control only needs the base level.
                frost: 16.,
                strength: 0.5,
                brightness: 0.,
                finish: Default::default(),
                group_edge: Default::default(),
                shape_flags: 0,
                shape_radii: [0.; 4],
                center_offset: 0.,
                spacing: 0.,
                members: 1,
                vertical: false,
                diameters: [0.; 3],
                button: false,
                dark: false,
                increased_contrast: false,
                inactive: false,
                opacity: 1.,
            },
        );
        let commands = encoder.finish();
        if !lifted && let Some(slot) = &self.ordinary {
            slot.yield_to_input();
        }
        // Bracket only the submit call. The replay process uses the same
        // system clock to bracket dispatch, and monotonic time for motion.
        #[cfg(debug_assertions)]
        let start = std::env::var_os("GLASS_SWITCH_SUBMIT").map(|_| std::time::SystemTime::now());
        #[cfg(debug_assertions)]
        let submit = (!lifted).then(preparation_timing::start).flatten();
        let _ = queue.submit([commands]);
        #[cfg(debug_assertions)]
        preparation_timing::end("probe", submit);
        #[cfg(debug_assertions)]
        if let Some(start) = start {
            let micros = |t: std::time::SystemTime| {
                t.duration_since(std::time::UNIX_EPOCH).unwrap().as_micros()
            };
            let end = std::time::SystemTime::now();
            eprintln!("switch submit_us={}..{}", micros(start), micros(end));
        }
    }

    pub(crate) fn target<'a>(&'a self, frame: &'a gpu::TextureView) -> &'a gpu::TextureView {
        self.intermediate.as_ref().map_or(frame, |(view, _)| view)
    }

    // The background warmup is a single, isolated draw. Its uniform
    // must never write into the live window's queued materials.
    pub(crate) fn draw(
        &self,
        device: &gpu::Device,
        encoder: &mut gpu::CommandEncoder,
        scene: &gpu::TextureView,
        lens: &GlassBackdrop,
    ) {
        let params = material(lens);
        let texture = &self.snapshot().texture;
        let footprint = Footprint::new(&params, (texture.width(), texture.height()));
        self.draw_regions(device, encoder, scene, lens, &params, footprint.regions());
    }

    fn draw_regions(
        &self,
        device: &gpu::Device,
        encoder: &mut gpu::CommandEncoder,
        scene: &gpu::TextureView,
        lens: &GlassBackdrop,
        params: &[f32; 28],
        regions: &[Region],
    ) {
        let buffer = device.create_buffer_init(&gpu::util::BufferInitDescriptor {
            label: Some("glass material"),
            contents: bytemuck::cast_slice(params),
            usage: gpu::BufferUsages::UNIFORM,
        });
        let selected = self.select_pipeline(device, lens);
        let group = group(
            device,
            selected,
            &self.snapshot().view,
            &self.sampler,
            Some(buffer.as_entire_buffer_binding()),
        );
        if let Some(write) = Region::paint(lens, &self.snapshot().texture) {
            let mut read = Footprint::default();
            read.regions[..regions.len()].copy_from_slice(regions);
            read.levels = regions.len();
            self.encode(
                encoder,
                scene,
                &[GlassDraw {
                    read,
                    write,
                    opacity: lens.opacity,
                    pipeline: selected,
                    binding: &group,
                }],
            );
        }
    }

    fn select_pipeline(&self, device: &gpu::Device, lens: &GlassBackdrop) -> &gpu::RenderPipeline {
        let standalone = standalone(lens);
        if let Some(lifted) = self.lifted.as_ref().and_then(|slot| slot.get())
            && standalone
            && !lens.vertical
            && lens.bend < 0.
        {
            lifted
        } else {
            // Reuse a previously built general pipeline if this is the first ordinary surface.
            let ordinary = self
                .ordinary
                .as_ref()
                .map(|slot| &slot.pipeline)
                .filter(|cell| standalone && (cell.get().is_some() || self.lens.get().is_none()));
            // Worker probes always use an intermediate scene. Only time
            // pipeline access on the direct, visible presentation path.
            #[cfg(debug_assertions)]
            let access = (self.intermediate.is_none() && ordinary.is_some() && lens.bend >= 0.)
                .then(preparation_timing::start)
                .flatten();
            let selected = ordinary.unwrap_or(&self.lens).get_or_init(|| {
                lens_pipeline(
                    device,
                    self.format,
                    surface_shader(ordinary.is_some()),
                    ordinary.is_some(),
                )
            });
            #[cfg(debug_assertions)]
            preparation_timing::end("access", access);
            selected
        }
    }

    pub(crate) fn prepare_frame(
        &mut self,
        device: &gpu::Device,
        queue: &gpu::Queue,
        extent: (u32, u32),
        direct: bool,
        lenses: &[GlassBackdrop],
    ) -> usize {
        // Resolve the deepest tap across all ordered paints before binding
        // any views. A resized window changes regions even for unchanged bytes.
        let resized = !self.matches_extent(extent);
        let mut levels = 1;
        let mut uploaded = 0;
        self.materials.truncate(lenses.len().div_ceil(PAGE_SLOTS));
        for (index, chunk) in lenses.chunks(PAGE_SLOTS).enumerate() {
            if index == self.materials.len() {
                self.materials.push(MaterialPage::new(device));
            }
            let page = &mut self.materials[index];
            page.footprints.truncate(chunk.len());
            let mut dirty = page.bytes.len()..0;
            for (slot, lens) in chunk.iter().enumerate() {
                let offset = slot * page.stride;
                let range = offset..offset + MATERIAL_BYTES;
                let params = material(lens);
                let bytes = bytemuck::bytes_of(&params);
                let changed = &page.bytes[range.clone()] != bytes;
                if changed {
                    dirty.start = dirty.start.min(range.start);
                    dirty.end = range.end;
                    page.bytes[range].copy_from_slice(bytes);
                }
                if slot == page.footprints.len() {
                    page.footprints.push(Footprint::new(&params, extent));
                } else if changed || resized {
                    page.footprints[slot] = Footprint::new(&params, extent);
                }
                levels = levels.max(page.footprints[slot].levels);
            }
            if !dirty.is_empty() {
                uploaded += dirty.len();
                queue.write_buffer(&page.buffer, dirty.start as u64, &page.bytes[dirty]);
            }
        }
        self.ensure_images(device, extent, direct, levels as u32);
        for (index, chunk) in lenses.chunks(PAGE_SLOTS).enumerate() {
            for (slot, lens) in chunk.iter().enumerate() {
                let page = &self.materials[index];
                let pipeline = self.select_pipeline(device, lens);
                // Implicit layouts belong to one pipeline. An ordinary surface
                // can become a button or a lifted switch at the very same index.
                if page.bindings[slot]
                    .as_ref()
                    .is_none_or(|(p, _)| p != pipeline)
                {
                    let binding = group(
                        device,
                        pipeline,
                        &self.snapshot().view,
                        &self.sampler,
                        Some(gpu::BufferBinding {
                            buffer: &page.buffer,
                            offset: (slot * page.stride) as u64,
                            size: gpu::BufferSize::new(MATERIAL_BYTES as u64),
                        }),
                    );
                    self.materials[index].bindings[slot] = Some((pipeline.clone(), binding));
                }
            }
        }
        uploaded
    }

    // Limit lookahead and stack use to one material page. A GPUI paint
    // boundary always starts a fresh plan, even within a uniform page.
    fn prepared_batches(
        &self,
        first: usize,
        lenses: &[GlassBackdrop],
        mut emit: impl FnMut(&[GlassDraw<'_>]),
    ) {
        let texture = &self.snapshot().texture;
        let mut visible = lenses.iter().enumerate().filter_map(|(i, lens)| {
            let write = Region::paint(lens, texture)?;
            let index = first + i;
            let page = &self.materials[index / PAGE_SLOTS];
            let slot = index % PAGE_SLOTS;
            let (pipeline, binding) = page.bindings[slot].as_ref().unwrap();
            Some(GlassDraw {
                read: page.footprints[slot],
                write,
                opacity: lens.opacity,
                pipeline,
                binding,
            })
        });
        while let Some(head) = visible.next() {
            if visible.size_hint().1 == Some(0) {
                emit(std::slice::from_ref(&head));
                break;
            }
            let mut batch = [head; PAGE_SLOTS];
            let mut len = 1;
            for draw in visible.by_ref().take(PAGE_SLOTS - 1) {
                batch[len] = draw;
                len += 1;
            }
            schedule(&mut batch[..len], &mut emit);
        }
    }

    pub(crate) fn draw_prepared(
        &self,
        encoder: &mut gpu::CommandEncoder,
        scene: &gpu::TextureView,
        first: usize,
        lenses: &[GlassBackdrop],
    ) {
        self.prepared_batches(first, lenses, |batch| self.encode(encoder, scene, batch));
    }

    fn encode(
        &self,
        encoder: &mut gpu::CommandEncoder,
        scene: &gpu::TextureView,
        draws: &[GlassDraw<'_>],
    ) {
        let snapshot = self.snapshot();
        let mut levels = 0;
        for draw in draws {
            let Some(&r) = draw.read.regions().first() else {
                continue;
            };
            levels = levels.max(draw.read.levels);
            let origin = gpu::Origin3d {
                x: r.x,
                y: r.y,
                z: 0,
            };
            encoder.copy_texture_to_texture(
                gpu::TexelCopyTextureInfo {
                    origin,
                    ..scene.texture().as_image_copy()
                },
                gpu::TexelCopyTextureInfo {
                    origin,
                    ..snapshot.texture.as_image_copy()
                },
                gpu::Extent3d {
                    width: r.right - r.x,
                    height: r.bottom - r.y,
                    depth_or_array_layers: 1,
                },
            );
        }
        // Finish every parent scissor before sampling it. A sparse
        // refresh must preserve the unmodified part of a deeper chain.
        // Very small targets can end at 1×1 before a full-depth request.
        for (level, (source, target)) in (1..levels).zip(&snapshot.mips) {
            let regions = draws.iter().filter_map(|d| d.read.regions().get(level));
            let full = regions.clone().any(|r| {
                r.x == 0
                    && r.y == 0
                    && r.right == (snapshot.texture.width() >> level).max(1)
                    && r.bottom == (snapshot.texture.height() >> level).max(1)
            });
            let load = if full {
                gpu::LoadOp::Clear(gpu::Color::TRANSPARENT)
            } else {
                gpu::LoadOp::Load
            };
            let mut pass = pass(encoder, target, load);
            pass.set_pipeline(&self.copy);
            pass.set_bind_group(0, source, &[]);
            if full {
                pass.draw(0..3, 0..1);
            } else {
                for region in regions {
                    region.scissor(&mut pass);
                    pass.draw(0..3, 0..1);
                }
            }
        }
        let mut pass = pass(encoder, scene, gpu::LoadOp::Load);
        let mut pipeline = None;
        let mut opacity = None;
        for draw in draws {
            if pipeline != Some(draw.pipeline) {
                pass.set_pipeline(draw.pipeline);
                pipeline = Some(draw.pipeline);
            }
            if opacity != Some(draw.opacity) {
                let a = f64::from(draw.opacity);
                pass.set_blend_constant(gpu::Color {
                    r: a,
                    g: a,
                    b: a,
                    a,
                });
                opacity = Some(draw.opacity);
            }
            draw.write.scissor(&mut pass);
            pass.set_bind_group(0, draw.binding, &[]);
            pass.draw(0..3, 0..1);
        }
    }

    pub(crate) fn present(&self, encoder: &mut gpu::CommandEncoder, target: &gpu::TextureView) {
        let Some((_, present_group)) = &self.intermediate else {
            return;
        };
        let mut pass = pass(encoder, target, gpu::LoadOp::Clear(gpu::Color::TRANSPARENT));
        pass.set_pipeline(&self.copy);
        pass.set_bind_group(0, present_group, &[]);
        pass.draw(0..3, 0..1);
    }
}
