// Offscreen readback of the GPUI shader. Compile with the scene.h produced
// alongside stitched_shaders.metal so Quad layouts and slot indices stay in sync.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include "scene.h"

_Static_assert(sizeof(Quad) == 224, "GPUI quad layout changed");

static id<MTLDevice> device;
static id<MTLCommandQueue> queue;
static id<MTLRenderPipelineState> pipeline, solid;
static id<MTLTexture> target, backdrop;

int prepare_replay(const char *source, char *name, size_t capacity) {
    @autoreleasepool {
        device = MTLCreateSystemDefaultDevice() ?: MTLCopyAllDevices().firstObject;
        if (!device) {
            fprintf(stderr, "No Metal device available to the readback process\n");
            return 0;
        }
        fprintf(stderr, "Compiling GPUI shaders on %s\n", device.name.UTF8String);
        NSError *error = nil;
        id<MTLLibrary> library = [device newLibraryWithSource:[NSString stringWithUTF8String:source]
                                                    options:nil error:&error];
        if (!library) {
            fprintf(stderr, "%s\n", error.description.UTF8String);
            return 0;
        }
        MTLRenderPipelineDescriptor *desc = [MTLRenderPipelineDescriptor new];
        desc.vertexFunction = [library newFunctionWithName:@"quad_vertex"];
        desc.fragmentFunction = [library newFunctionWithName:@"glass_fragment"];
        MTLRenderPipelineColorAttachmentDescriptor *color = desc.colorAttachments[0];
        color.pixelFormat = MTLPixelFormatBGRA8Unorm;
        color.blendingEnabled = YES;
        color.sourceRGBBlendFactor = MTLBlendFactorSourceAlpha;
        color.destinationRGBBlendFactor = MTLBlendFactorOneMinusSourceAlpha;
        color.sourceAlphaBlendFactor = color.destinationAlphaBlendFactor = MTLBlendFactorOne;
        pipeline = [device newRenderPipelineStateWithDescriptor:desc error:&error];
        desc.fragmentFunction = [library newFunctionWithName:@"quad_fragment"];
        solid = [device newRenderPipelineStateWithDescriptor:desc error:&error];
        queue = [device newCommandQueue];
        if (!pipeline || !solid || !queue) {
            fprintf(stderr, "%s\n", error.description.UTF8String);
            return 0;
        }
        // The name's UTF8String can expire when the autorelease pool drains.
        return [device.name getCString:name maxLength:capacity encoding:NSUTF8StringEncoding];
    }
}

// Translate the shared replay uniforms into the host's generated Quad type.
static Quad lens(const float *p, int w, int h) {
    Quad q = {0};
    q.bounds.origin.x = p[0] - p[2];
    q.bounds.origin.y = p[1] - p[3];
    q.bounds.size.width = 2 * p[2];
    q.bounds.size.height = 2 * p[3];
    q.content_mask.bounds.size.width = w;
    q.content_mask.bounds.size.height = h;
    q.background.solid.a = 1;
    q.corner_radii.top_left = q.corner_radii.top_right = p[4];
    q.corner_radii.bottom_left = q.corner_radii.bottom_right = p[4];
    q.glass_scale = p[5];
    q.glass_bend = p[6];
    q.glass_frost = p[7];
    q.glass_strength = p[8];
    q.glass_dark = p[9];
    q.glass_increased_contrast = p[11];
    q.glass_brightness = p[12];
    q.glass_center_offset = p[13];
    q.glass_spacing = p[14];
    q.glass_members = p[15];
    memcpy(q.glass_diameters, p + 16, sizeof(q.glass_diameters));
    q.glass_flags = (uint8_t)p[19] | (p[10] ? 4 : 0);
    q.glass_finish = (GlassFinish){p[21], p[22], p[23], p[24]};
    q.glass_group_edge = (GlassGroupEdge){roundf(255*p[25]), roundf(255*p[26]), roundf(255*p[27]), roundf(255*p[20])};
    return q;
}

// Source rectangles are planned by GPUI's Rust geometry using the same uniforms.
typedef struct {
    float lens[28];
    uint32_t count, x, y, width, height, left, top, cols, rows, levels, index;
} ReplayPass;

typedef size_t (*Upload)(const Quad *, uint32_t, void *, size_t, size_t);

// Zero selects the render target. All snapshots include at least level zero.
static id<MTLTexture> texture(int w, int h, NSUInteger levels) {
    BOOL snapshot = levels != 0;
    MTLTextureDescriptor *desc = [MTLTextureDescriptor
        texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm width:w height:h mipmapped:NO];
    desc.storageMode = snapshot ? MTLStorageModePrivate : MTLStorageModeShared;
    desc.usage = snapshot ? MTLTextureUsageShaderRead : MTLTextureUsageRenderTarget;
    if (snapshot) desc.mipmapLevelCount = levels;
    return [device newTextureWithDescriptor:desc];
}

// Draw the same 2× opaque rectangles as toolbar_layers.paint_pair. Keeping
// these in the command buffer exercises the dependency between glass draws.
static Quad rectangle(float x, float y, float w, float h, Hsla color) {
    Quad q = {0};
    q.bounds.origin.x = x - w / 2;
    q.bounds.origin.y = y - h / 2;
    q.bounds.size.width = w;
    q.bounds.size.height = h;
    q.content_mask.bounds.size.width = target.width;
    q.content_mask.bounds.size.height = target.height;
    q.background.solid = color;
    return q;
}

static void overlay(id<MTLRenderCommandEncoder> draw, const float *lens, BOOL last) {
    float x = lens[0], y = lens[1], offset = lens[13];
    Hsla white = { .l = 1, .a = 1 };
    Quad quads[4] = {
        rectangle(x - offset, y, 16, 8, white),
        rectangle(x + offset, y, 16, 8, white),
        rectangle(x + offset, y, 8, 16, white),
        rectangle(320, 400, 8, 8, (Hsla){.h = 4.f/9.f, .s = .6f, .l = .5f, .a = 1}),
    };
    [draw setRenderPipelineState:solid];
    [draw setVertexBytes:quads length:sizeof(quads) atIndex:QuadInputIndex_Quads];
    [draw setFragmentBytes:quads length:sizeof(quads) atIndex:QuadInputIndex_Quads];
    [draw drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:6 instanceCount:(last ? 4 : 3)];
}

static BOOL encode(id<MTLCommandBuffer> commands, const ReplayPass *p, BOOL labels, BOOL last,
                   id<MTLBuffer> instances, NSUInteger offset) {
    if (!p->levels || p->levels > 5) return NO;
    if (backdrop.width != p->width || backdrop.height != p->height ||
        backdrop.mipmapLevelCount < p->levels) {
        backdrop = texture(p->width, p->height, p->levels);
    }
    if (!backdrop) return NO;
    id<MTLBlitCommandEncoder> blit = [commands blitCommandEncoder];
    [blit copyFromTexture:target sourceSlice:0 sourceLevel:0 sourceOrigin:MTLOriginMake(p->left, p->top, 0)
               sourceSize:MTLSizeMake(p->cols, p->rows, 1) toTexture:backdrop destinationSlice:0
         destinationLevel:0 destinationOrigin:MTLOriginMake(p->left - p->x, p->top - p->y, 0)];
    if (p->levels > 1) [blit generateMipmapsForTexture:backdrop];
    [blit endEncoding];

    MTLRenderPassDescriptor *pass = [MTLRenderPassDescriptor renderPassDescriptor];
    pass.colorAttachments[0].texture = target;
    pass.colorAttachments[0].loadAction = MTLLoadActionLoad;
    pass.colorAttachments[0].storeAction = MTLStoreActionStore;
    id<MTLRenderCommandEncoder> draw = [commands renderCommandEncoderWithDescriptor:pass];
    [draw setRenderPipelineState:pipeline];
    const float vertices[] = {0,0, 1,0, 0,1, 0,1, 1,0, 1,1};
    Size_DevicePixels size = {(int)target.width, (int)target.height};
    const float origin[] = {p->x, p->y};
    [draw setVertexBytes:vertices length:sizeof(vertices) atIndex:QuadInputIndex_Vertices];
    [draw setVertexBytes:&size length:sizeof(size) atIndex:QuadInputIndex_ViewportSize];
    [draw setFragmentBytes:origin length:sizeof(origin) atIndex:0];
    [draw setFragmentTexture:backdrop atIndex:0];
    if (instances) {
        [draw setVertexBuffer:instances offset:offset atIndex:QuadInputIndex_Quads];
        [draw setFragmentBuffer:instances offset:offset atIndex:QuadInputIndex_Quads];
        [draw drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:6 instanceCount:p->count];
    } else {
        // setBytes is limited to 4 KiB. Keep larger runs in the same render pass.
        Quad quads[16];
        for (uint32_t start = 0; start < p->count; start += 16) {
            uint32_t count = MIN(16u, p->count - start);
            for (uint32_t i = 0; i < count; ++i) {
                quads[i] = lens(p[start+i].lens, size.width, size.height);
            }
            [draw setVertexBytes:quads length:count*sizeof(Quad) atIndex:QuadInputIndex_Quads];
            [draw setFragmentBytes:quads length:count*sizeof(Quad) atIndex:QuadInputIndex_Quads];
            [draw drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:6 instanceCount:count];
        }
    }
    if (labels) overlay(draw, p->lens, last);
    [draw endEncoding];
    return YES;
}

// Keep full-reference allocations out of the subsequent reuse study.
void reset_snapshot(void) { backdrop = nil; }
int snapshot_levels(void) { return (int)backdrop.mipmapLevelCount; }

// The GPU timestamps exclude CPU transfer and presentation. A virtual device
// may not report them. In that case the comparison can still grade the pixels.
double render_replay(int w, int h, void *pixels, const ReplayPass *passes, int count, int labels, Upload upload) {
    @autoreleasepool {
        if (target.width != w || target.height != h) target = texture(w, h, 0);
        if (!target) return -1;
        MTLRegion region = MTLRegionMake2D(0, 0, w, h);
        [target replaceRegion:region mipmapLevel:0 withBytes:pixels bytesPerRow:w*4];
        id<MTLCommandBuffer> commands = [queue commandBuffer];
        // Exercise production writes at nonzero aligned offsets. Each pass
        // needs at most 224 bytes per quad plus alignment to 256 bytes.
        id<MTLBuffer> instances = nil;
        if (upload) {
            instances = [device newBufferWithLength:256ul * (count + 1) options:MTLResourceStorageModeShared];
            if (!instances) return -1;
        }
        for (int i = 0; i < count; ) {
            uint32_t n = passes[i].count;
            if (!n || n > count - i || (labels && n != 1)) return -1;
            NSUInteger offset = 256ul * (i + 1);
            if (upload) {
                Quad window[32] = {0};
                uint32_t mask = 0;
                for (uint32_t j = 0; j < n; j++) {
                    uint32_t index = passes[i+j].index;
                    if (index/32 != passes[i].index/32 || (j && index <= passes[i+j-1].index)) return -1;
                    window[index%32] = lens(passes[i+j].lens, w, h);
                    mask |= 1u << (index%32);
                }
                size_t end = upload(window, mask, instances.contents, offset, instances.length);
                if (end != offset + n*sizeof(Quad)) return -1;
            }
            if (!encode(commands, &passes[i], labels, i + n == count, instances, offset)) return -1;
            i += n;
        }
        [commands commit];
        [commands waitUntilCompleted];
        if (commands.status != MTLCommandBufferStatusCompleted) {
            fprintf(stderr, "%s\n", commands.error.description.UTF8String);
            return -1;
        }
        [target getBytes:pixels bytesPerRow:w*4 fromRegion:region mipmapLevel:0];
        return (commands.GPUEndTime - commands.GPUStartTime) * 1000.;
    }
}
