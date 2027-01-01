// Replay the standalone glass material and GPUI's ordinary opaque overlay.
// Only the latter uses the Quad type generated in scene.h.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include "scene.h"

enum { MaterialStride = 256 }; // aligned constant-buffer control

static id<MTLDevice> device;
static id<MTLCommandQueue> queue;
static id<MTLRenderPipelineState> pipeline, solid;
static id<MTLTexture> target, backdrop;

int prepare_replay(const char *glass, const char *source, char *name, size_t capacity) {
    @autoreleasepool {
        device = MTLCreateSystemDefaultDevice() ?: MTLCopyAllDevices().firstObject;
        if (!device) {
            fprintf(stderr, "No Metal device available to the readback process\n");
            return 0;
        }
        fprintf(stderr, "Compiling GPUI shaders on %s\n", device.name.UTF8String);
        NSError *error = nil;
        id<MTLLibrary> library = [device newLibraryWithSource:[NSString stringWithUTF8String:glass]
                                                    options:nil error:&error];
        if (!library) {
            fprintf(stderr, "%s\n", error.description.UTF8String);
            return 0;
        }
        MTLRenderPipelineDescriptor *desc = [MTLRenderPipelineDescriptor new];
        desc.vertexFunction = [library newFunctionWithName:@"vertex_"];
        desc.fragmentFunction = [library newFunctionWithName:@"fragment_"];
        MTLRenderPipelineColorAttachmentDescriptor *color = desc.colorAttachments[0];
        color.pixelFormat = MTLPixelFormatBGRA8Unorm;
        color.blendingEnabled = YES;
        color.sourceRGBBlendFactor = color.sourceAlphaBlendFactor = MTLBlendFactorBlendAlpha;
        color.destinationRGBBlendFactor = color.destinationAlphaBlendFactor = MTLBlendFactorOneMinusBlendAlpha;
        pipeline = [device newRenderPipelineStateWithDescriptor:desc error:&error];
        library = [device newLibraryWithSource:[NSString stringWithUTF8String:source]
                                        options:nil error:&error];
        if (!library) {
            fprintf(stderr, "%s\n", error.description.UTF8String);
            return 0;
        }
        color.blendingEnabled = NO;
        desc.vertexFunction = [library newFunctionWithName:@"opaque_quad_vertex"];
        desc.fragmentFunction = [library newFunctionWithName:@"opaque_quad_fragment"];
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

// Source rectangles are planned by GPUI's Rust geometry using the same uniforms.
typedef struct {
    float lens[28];
    uint32_t count, x, y, width, height, left, top, cols, rows, levels, index;
} ReplayPass;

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
    Size_DevicePixels size = {(int)target.width, (int)target.height};
    float depth = 0.;
    uint32_t count = last ? 4 : 3;
    [draw setRenderPipelineState:solid];
    [draw setScissorRect:(MTLScissorRect){0, 0, target.width, target.height}];
    [draw setVertexBytes:&size length:sizeof(size) atIndex:GlobalInputIndex_ViewportSize];
    [draw setVertexBytes:&depth length:sizeof(depth) atIndex:GlobalInputIndex_DepthScale];
    [draw setVertexBytes:quads length:sizeof(quads) atIndex:QuadInputIndex_Quads];
    [draw setVertexBytes:&count length:sizeof(count) atIndex:QuadInputIndex_QuadCount];
    [draw drawPrimitives:MTLPrimitiveTypeTriangleStrip vertexStart:0 vertexCount:4 instanceCount:count];
}

static BOOL encode(id<MTLCommandBuffer> commands, const ReplayPass *p, BOOL labels, BOOL last,
                   id<MTLBuffer> instances, NSUInteger offset) {
    if (!p->levels || p->levels > 5) return NO;
    if (backdrop.width != p->width || backdrop.height != p->height ||
        backdrop.mipmapLevelCount != p->levels) {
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
    const float origin[] = {p->x, p->y};
    [draw setBlendColorRed:0 green:0 blue:0 alpha:1];
    [draw setFragmentBytes:origin length:sizeof(origin) atIndex:1];
    [draw setFragmentTexture:backdrop atIndex:0];
    for (uint32_t i = 0; i < p->count; ++i) {
        // Match native_glass::draw. The material is in snapshot coordinates,
        // but its scissor rectangle is in drawable pixels.
        const float *q = p[i].lens;
        float outset = 0;
        if (!q[10] && !q[11] && (q[15] > 1 || ((uint8_t)q[19] & 2) || q[14] < 0))
            outset = ceilf(q[5] * (q[27] > 0 ? 10 : 1));
        int x = MAX(0, (int)floorf(q[0] - q[2] - outset));
        int y = MAX(0, (int)floorf(q[1] - q[3] - outset));
        int r = MIN((int)target.width, (int)ceilf(q[0] + q[2] + outset));
        int b = MIN((int)target.height, (int)ceilf(q[1] + q[3] + outset));
        if (r <= x || b <= y) continue;
        [draw setScissorRect:(MTLScissorRect){x, y, r - x, b - y}];
        float material[28];
        memcpy(material, q, sizeof(material));
        material[0] -= origin[0];
        material[1] -= origin[1];
        if (instances) {
            NSUInteger slot = offset + i * MaterialStride;
            memcpy((uint8_t *)instances.contents + slot, material, sizeof(material));
            [draw setFragmentBuffer:instances offset:slot atIndex:0];
        } else {
            [draw setFragmentBytes:material length:sizeof(material) atIndex:0];
        }
        [draw drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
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
double render_replay(int w, int h, void *pixels, const ReplayPass *passes, int count, int labels, int upload) {
    @autoreleasepool {
        if (target.width != w || target.height != h) target = texture(w, h, 0);
        if (!target) return -1;
        MTLRegion region = MTLRegionMake2D(0, 0, w, h);
        [target replaceRegion:region mipmapLevel:0 withBytes:pixels bytesPerRow:w*4];
        id<MTLCommandBuffer> commands = [queue commandBuffer];
        // Compare GPUI's inline material upload with an aligned MTLBuffer.
        id<MTLBuffer> instances = nil;
        if (upload) {
            instances = [device newBufferWithLength:MaterialStride * (count + 1) options:MTLResourceStorageModeShared];
            if (!instances) return -1;
        }
        for (int i = 0; i < count; ) {
            uint32_t n = passes[i].count;
            if (!n || n > count - i || (labels && n != 1)) return -1;
            NSUInteger offset = MaterialStride * (i + 1);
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
