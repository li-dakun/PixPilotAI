// PixPilotAI C++ 图像引擎（pybind11 扩展：pixpilot_image_engine）
//
// 对 HxWx3、uint8、RGB 的 numpy 数组实现核心图像算子：
//   - resize        双线性缩放
//   - adjust        影调（亮度/对比度/饱和度），对齐 PIL ImageEnhance 语义
//   - gaussian_blur 可分离高斯模糊（边缘 clamp）
//   - unsharp       USM 锐化（amount=1 不变，>1 增强）
//
// 由 engine 的 imaging.native 桥接调用；未编译时 Python 侧自动回退 PIL。
#include <Python.h>

// 兼容垫片：CPython 3.11.0b2（beta）尚无 PyCode_GetVarnames，pybind11 在该版本下编译失败。
// 仅对该 beta 及更早预发布版本（< 3.11.0b3）补一个等价实现；正式版 3.11.0 与 3.12+ 不会触发，
// 因此不影响 CI / 生产环境。
#if defined(PY_VERSION_HEX) && PY_VERSION_HEX < 0x030B00B3
static PyObject *PyCode_GetVarnames(PyCodeObject *code) {
    return PyObject_GetAttrString(reinterpret_cast<PyObject *>(code), "co_varnames");
}
#endif

#include <pybind11/numpy.h>
#include <pybind11/pybind11.h>

#include <algorithm>
#include <cmath>
#include <thread>
#include <vector>

namespace py = pybind11;
using Arr = py::array_t<uint8_t, py::array::c_style | py::array::forcecast>;
using ArrF = py::array_t<float, py::array::c_style | py::array::forcecast>;

static inline uint8_t clamp_u8(float v) {
    if (v <= 0.f) return 0;
    if (v >= 255.f) return 255;
    return static_cast<uint8_t>(v + 0.5f);
}

static inline float clampf(float v, float lo, float hi) {
    return v < lo ? lo : (v > hi ? hi : v);
}

// sRGB（IEC 61966-2-1）编解码：曝光/白平衡需在线性光下进行，方与 Photoshop/ACR 一致。
static inline float srgb_to_linear(float c) {
    c = clampf(c, 0.f, 1.f);
    return c <= 0.04045f ? c / 12.92f : std::pow((c + 0.055f) / 1.055f, 2.4f);
}
static inline float linear_to_srgb(float c) {
    c = clampf(c, 0.f, 1.f);
    return c <= 0.0031308f ? c * 12.92f : 1.055f * std::pow(c, 1.f / 2.4f) - 0.055f;
}

// RGB(0..1) ↔ HSV(H:0..360, S/V:0..1)，与 OpenCV 浮点 HSV 公式一致，仅用于饱和度调整。
static inline void rgb_to_hsv(float r, float g, float b, float& h, float& s, float& v) {
    float mx = std::max(r, std::max(g, b));
    float mn = std::min(r, std::min(g, b));
    float d = mx - mn;
    v = mx;
    s = mx <= 0.f ? 0.f : d / mx;
    if (d <= 0.f) {
        h = 0.f;
        return;
    }
    if (mx == r) h = 60.f * std::fmod((g - b) / d, 6.f);
    else if (mx == g) h = 60.f * ((b - r) / d + 2.f);
    else h = 60.f * ((r - g) / d + 4.f);
    if (h < 0.f) h += 360.f;
}
static inline void hsv_to_rgb(float h, float s, float v, float& r, float& g, float& b) {
    float c = v * s;
    float hp = h / 60.f;
    float x = c * (1.f - std::fabs(std::fmod(hp, 2.f) - 1.f));
    float m = v - c;
    float r1 = 0.f, g1 = 0.f, b1 = 0.f;
    if (hp < 1.f) { r1 = c; g1 = x; }
    else if (hp < 2.f) { r1 = x; g1 = c; }
    else if (hp < 3.f) { g1 = c; b1 = x; }
    else if (hp < 4.f) { g1 = x; b1 = c; }
    else if (hp < 5.f) { r1 = x; b1 = c; }
    else { r1 = c; b1 = x; }
    r = r1 + m;
    g = g1 + m;
    b = b1 + m;
}

static void check_rgb(const Arr& a) {
    if (a.ndim() != 3 || a.shape(2) != 3)
        throw std::runtime_error("expected an HxWx3 uint8 RGB array");
}

// 影调：亮度→饱和度→对比度，逐步 clamp，复刻 PIL ImageEnhance 链式语义。
static Arr adjust(Arr input, float brightness, float contrast, float saturation) {
    check_rgb(input);
    auto in = input.unchecked<3>();
    const py::ssize_t H = input.shape(0), W = input.shape(1);
    std::vector<float> tmp(static_cast<size_t>(H) * W * 3);
    double luma_sum = 0.0;

    for (py::ssize_t y = 0; y < H; ++y) {
        for (py::ssize_t x = 0; x < W; ++x) {
            float r = std::min(255.f, std::max(0.f, in(y, x, 0) * brightness));
            float g = std::min(255.f, std::max(0.f, in(y, x, 1) * brightness));
            float b = std::min(255.f, std::max(0.f, in(y, x, 2) * brightness));
            // PIL Color：转 L 灰度再按 saturation 混合
            float L = std::round(0.299f * r + 0.587f * g + 0.114f * b);
            r = std::min(255.f, std::max(0.f, L + (r - L) * saturation));
            g = std::min(255.f, std::max(0.f, L + (g - L) * saturation));
            b = std::min(255.f, std::max(0.f, L + (b - L) * saturation));
            size_t idx = (static_cast<size_t>(y) * W + x) * 3;
            tmp[idx] = r;
            tmp[idx + 1] = g;
            tmp[idx + 2] = b;
            luma_sum += 0.299 * r + 0.587 * g + 0.114 * b;
        }
    }

    // PIL Contrast：以全图 L 均值（取整）为灰底混合
    float mean = std::round(static_cast<float>(luma_sum / (static_cast<double>(H) * W)));
    Arr out(std::vector<py::ssize_t>{H, W, 3});
    auto o = out.mutable_unchecked<3>();
    for (py::ssize_t y = 0; y < H; ++y) {
        for (py::ssize_t x = 0; x < W; ++x) {
            size_t idx = (static_cast<size_t>(y) * W + x) * 3;
            for (int c = 0; c < 3; ++c)
                o(y, x, c) = clamp_u8(mean + (tmp[idx + c] - mean) * contrast);
        }
    }
    return out;
}

static std::vector<float> gaussian_kernel(float sigma, int& radius) {
    radius = std::max(1, static_cast<int>(std::ceil(sigma * 2.5f)));
    std::vector<float> k(static_cast<size_t>(2 * radius + 1));
    float two_s2 = 2.f * sigma * sigma;
    float sum = 0.f;
    for (int i = -radius; i <= radius; ++i) {
        float v = std::exp(-static_cast<float>(i * i) / two_s2);
        k[static_cast<size_t>(i + radius)] = v;
        sum += v;
    }
    for (auto& v : k) v /= sum;
    return k;
}

static std::vector<float> blur_to_float(const Arr& input, float radius) {
    auto in = input.unchecked<3>();
    const py::ssize_t H = input.shape(0), W = input.shape(1);
    const size_t n = static_cast<size_t>(H) * W * 3;
    std::vector<float> src(n), mid(n), dst(n);
    for (py::ssize_t y = 0; y < H; ++y)
        for (py::ssize_t x = 0; x < W; ++x)
            for (int c = 0; c < 3; ++c)
                src[(static_cast<size_t>(y) * W + x) * 3 + c] = in(y, x, c);

    if (radius <= 0.f) return src;
    int rad;
    auto k = gaussian_kernel(radius, rad);

    // 水平
    for (py::ssize_t y = 0; y < H; ++y) {
        for (py::ssize_t x = 0; x < W; ++x) {
            for (int c = 0; c < 3; ++c) {
                float acc = 0.f;
                for (int j = -rad; j <= rad; ++j) {
                    py::ssize_t xi = std::min<py::ssize_t>(W - 1, std::max<py::ssize_t>(0, x + j));
                    acc += src[(static_cast<size_t>(y) * W + xi) * 3 + c] * k[static_cast<size_t>(j + rad)];
                }
                mid[(static_cast<size_t>(y) * W + x) * 3 + c] = acc;
            }
        }
    }
    // 垂直
    for (py::ssize_t y = 0; y < H; ++y) {
        for (py::ssize_t x = 0; x < W; ++x) {
            for (int c = 0; c < 3; ++c) {
                float acc = 0.f;
                for (int j = -rad; j <= rad; ++j) {
                    py::ssize_t yi = std::min<py::ssize_t>(H - 1, std::max<py::ssize_t>(0, y + j));
                    acc += mid[(static_cast<size_t>(yi) * W + x) * 3 + c] * k[static_cast<size_t>(j + rad)];
                }
                dst[(static_cast<size_t>(y) * W + x) * 3 + c] = acc;
            }
        }
    }
    return dst;
}

static Arr gaussian_blur(Arr input, float radius) {
    check_rgb(input);
    const py::ssize_t H = input.shape(0), W = input.shape(1);
    std::vector<float> blurred = blur_to_float(input, radius);
    Arr out(std::vector<py::ssize_t>{H, W, 3});
    auto o = out.mutable_unchecked<3>();
    for (py::ssize_t y = 0; y < H; ++y)
        for (py::ssize_t x = 0; x < W; ++x)
            for (int c = 0; c < 3; ++c)
                o(y, x, c) = clamp_u8(blurred[(static_cast<size_t>(y) * W + x) * 3 + c]);
    return out;
}

static Arr unsharp(Arr input, float amount, float radius) {
    check_rgb(input);
    auto in = input.unchecked<3>();
    const py::ssize_t H = input.shape(0), W = input.shape(1);
    std::vector<float> blurred = blur_to_float(input, radius);
    float k = amount - 1.f;  // amount=1 → 原图
    Arr out(std::vector<py::ssize_t>{H, W, 3});
    auto o = out.mutable_unchecked<3>();
    for (py::ssize_t y = 0; y < H; ++y) {
        for (py::ssize_t x = 0; x < W; ++x) {
            for (int c = 0; c < 3; ++c) {
                float orig = in(y, x, c);
                float bl = blurred[(static_cast<size_t>(y) * W + x) * 3 + c];
                o(y, x, c) = clamp_u8(orig + (orig - bl) * k);
            }
        }
    }
    return out;
}

static Arr resize(Arr input, int out_w, int out_h) {
    check_rgb(input);
    if (out_w <= 0 || out_h <= 0) throw std::runtime_error("resize: width/height must be > 0");
    auto in = input.unchecked<3>();
    const py::ssize_t H = input.shape(0), W = input.shape(1);
    Arr out(std::vector<py::ssize_t>{static_cast<py::ssize_t>(out_h), static_cast<py::ssize_t>(out_w), 3});
    auto o = out.mutable_unchecked<3>();
    float sx = static_cast<float>(W) / out_w;
    float sy = static_cast<float>(H) / out_h;
    for (int oy = 0; oy < out_h; ++oy) {
        float fy = (oy + 0.5f) * sy - 0.5f;
        int y0 = static_cast<int>(std::floor(fy));
        float dy = fy - y0;
        int y0c = std::min<int>(static_cast<int>(H) - 1, std::max(0, y0));
        int y1c = std::min<int>(static_cast<int>(H) - 1, std::max(0, y0 + 1));
        for (int ox = 0; ox < out_w; ++ox) {
            float fx = (ox + 0.5f) * sx - 0.5f;
            int x0 = static_cast<int>(std::floor(fx));
            float dx = fx - x0;
            int x0c = std::min<int>(static_cast<int>(W) - 1, std::max(0, x0));
            int x1c = std::min<int>(static_cast<int>(W) - 1, std::max(0, x0 + 1));
            for (int c = 0; c < 3; ++c) {
                float v00 = in(y0c, x0c, c), v01 = in(y0c, x1c, c);
                float v10 = in(y1c, x0c, c), v11 = in(y1c, x1c, c);
                float top = v00 + (v01 - v00) * dx;
                float bot = v10 + (v11 - v10) * dx;
                o(oy, ox, c) = clamp_u8(top + (bot - top) * dy);
            }
        }
    }
    return out;
}

// 成片风格（相机优化校准）单程渲染：在 float RGB[0,1] 上按真实色彩学顺序处理。
//   线性光下曝光+白平衡 → 通道 gamma → 黑场 → S 曲线对比 → 分离色调 → 饱和/自然饱和。
// 与 Python 参考实现逐步等价，但单遍像素循环、无 uint8 往返量化，速度与保真度更高。
static ArrF apply_film_look(ArrF input,
                            float wb_r, float wb_g, float wb_b, float exposure,
                            float black_point, float contrast, float pivot,
                            float cg_r, float cg_g, float cg_b,
                            float saturation, float vibrance,
                            float sh_r, float sh_g, float sh_b,
                            float hi_r, float hi_g, float hi_b, float split) {
    if (input.ndim() != 3 || input.shape(2) != 3)
        throw std::runtime_error("expected an HxWx3 float RGB array");
    const py::ssize_t H = input.shape(0), W = input.shape(1);
    ArrF out(std::vector<py::ssize_t>{H, W, 3});
    const float* ip = input.data();
    float* op = out.mutable_data();

    const bool do_lin = std::fabs(exposure) > 1e-3f || std::fabs(wb_r - 1.f) > 1e-3f ||
                        std::fabs(wb_g - 1.f) > 1e-3f || std::fabs(wb_b - 1.f) > 1e-3f;
    const float expg = std::pow(2.f, exposure);
    const bool do_cg = std::fabs(cg_r - 1.f) > 1e-3f || std::fabs(cg_g - 1.f) > 1e-3f ||
                       std::fabs(cg_b - 1.f) > 1e-3f;
    const bool do_bp = std::fabs(black_point) > 1e-3f;
    const bool do_sc = contrast > 1e-3f;
    const bool do_split = split > 1e-3f;
    const bool do_sat = std::fabs(saturation) > 1e-3f || std::fabs(vibrance) > 1e-3f;

    // S 曲线常数（与 Python _s_curve 归一化一致）
    const float k = 4.f + contrast * 8.f;
    const float sc0 = 1.f / (1.f + std::exp(-k * (0.f - pivot)));
    const float sc1 = 1.f / (1.f + std::exp(-k * (1.f - pivot)));
    const float sc_norm = std::max(1e-6f, sc1 - sc0);
    auto scurve = [&](float v) {
        float s = 1.f / (1.f + std::exp(-k * (v - pivot)));
        float n = (s - sc0) / sc_norm;
        return v * (1.f - contrast) + n * contrast;
    };

    // 逐行分带多线程：每像素含多次 pow/exp，纯算力受限，多核近线性加速。
    auto process_rows = [&](py::ssize_t y0, py::ssize_t y1) {
        for (py::ssize_t y = y0; y < y1; ++y) {
            const float* irow = ip + static_cast<size_t>(y) * W * 3;
            float* orow = op + static_cast<size_t>(y) * W * 3;
            for (py::ssize_t x = 0; x < W; ++x) {
                const size_t i = static_cast<size_t>(x) * 3;
                float r = clampf(irow[i], 0.f, 1.f);
                float g = clampf(irow[i + 1], 0.f, 1.f);
                float b = clampf(irow[i + 2], 0.f, 1.f);

            // 曝光 + 白平衡：线性光增益
            if (do_lin) {
                float lr = clampf(srgb_to_linear(r) * expg * wb_r, 0.f, 1.f);
                float lg = clampf(srgb_to_linear(g) * expg * wb_g, 0.f, 1.f);
                float lb = clampf(srgb_to_linear(b) * expg * wb_b, 0.f, 1.f);
                r = linear_to_srgb(lr);
                g = linear_to_srgb(lg);
                b = linear_to_srgb(lb);
            }
            // 通道 gamma（显示域，整体色偏）
            if (do_cg) {
                r = std::pow(clampf(r, 0.f, 1.f), cg_r);
                g = std::pow(clampf(g, 0.f, 1.f), cg_g);
                b = std::pow(clampf(b, 0.f, 1.f), cg_b);
            }
            r = clampf(r, 0.f, 1.f); g = clampf(g, 0.f, 1.f); b = clampf(b, 0.f, 1.f);
            // 黑场：>0 压黑增通透；<0 提黑做哑光
            if (do_bp) {
                if (black_point > 0.f) {
                    float inv = 1.f - black_point;
                    r = (r - black_point) / inv;
                    g = (g - black_point) / inv;
                    b = (b - black_point) / inv;
                } else {
                    r = r * (1.f + black_point) - black_point;
                    g = g * (1.f + black_point) - black_point;
                    b = b * (1.f + black_point) - black_point;
                }
                r = clampf(r, 0.f, 1.f); g = clampf(g, 0.f, 1.f); b = clampf(b, 0.f, 1.f);
            }
            // 影调 S 曲线
            if (do_sc) {
                r = clampf(scurve(r), 0.f, 1.f);
                g = clampf(scurve(g), 0.f, 1.f);
                b = clampf(scurve(b), 0.f, 1.f);
            }
            // 分离色调（按亮度把阴影/高光分别染色）
            if (do_split) {
                float luma = 0.2126f * r + 0.7152f * g + 0.0722f * b;
                float sh = std::pow(1.f - luma, 1.6f);
                float hi = std::pow(luma, 1.6f);
                r = clampf(r + split * (sh_r * sh + hi_r * hi), 0.f, 1.f);
                g = clampf(g + split * (sh_g * sh + hi_g * hi), 0.f, 1.f);
                b = clampf(b + split * (sh_b * sh + hi_b * hi), 0.f, 1.f);
            }
            // 饱和 / 自然饱和（HSV 上仅改 S，保留色相与明度）
            if (do_sat) {
                float h, s, v;
                rgb_to_hsv(r, g, b, h, s, v);
                if (std::fabs(saturation) > 1e-3f) s = s * (1.f + saturation);
                if (std::fabs(vibrance) > 1e-3f) s = s + vibrance * (1.f - s) * 0.9f;
                s = clampf(s, 0.f, 1.f);
                hsv_to_rgb(h, s, v, r, g, b);
            }

                orow[i] = clampf(r, 0.f, 1.f);
                orow[i + 1] = clampf(g, 0.f, 1.f);
                orow[i + 2] = clampf(b, 0.f, 1.f);
            }
        }
    };

    // 释放 GIL 后多线程处理（不触碰任何 Python 对象，仅读写已分配缓冲）。
    {
        py::gil_scoped_release release;
        unsigned hw = std::thread::hardware_concurrency();
        py::ssize_t nthreads = static_cast<py::ssize_t>(hw == 0 ? 1u : hw);
        // 小图不值得开线程
        if (nthreads <= 1 || H < 64) {
            process_rows(0, H);
        } else {
            if (nthreads > H) nthreads = H;
            std::vector<std::thread> pool;
            pool.reserve(static_cast<size_t>(nthreads));
            py::ssize_t chunk = (H + nthreads - 1) / nthreads;
            for (py::ssize_t t = 0; t < nthreads; ++t) {
                py::ssize_t y0 = t * chunk;
                py::ssize_t y1 = std::min(H, y0 + chunk);
                if (y0 >= y1) break;
                pool.emplace_back(process_rows, y0, y1);
            }
            for (auto& th : pool) th.join();
        }
    }
    return out;
}

// 尼康优化校准（Picture Control）渲染：用从 .NP3/.NCP 解析出的真实参数复刻成片。
//   白/黑电平(Levels) → 阴影/亮部(亮度蒙版) → 对比度(S曲线) → 自定义色调曲线 →
//   饱和度 → 颜色混合器(8 色相带 HSL)。参数取值均为 NX Studio 单位 [-100,100]。
static ArrF apply_picture_control(ArrF input,
                                  float contrast, float highlights, float shadows,
                                  float white_level, float black_level, float saturation,
                                  py::array_t<float> color_mixer,  // (24,)=8带×(H,S,L)，空=不启用
                                  py::array_t<float> tone_curve,   // (256,) 值域[0,1]，空=不启用
                                  int curve_active) {
    if (input.ndim() != 3 || input.shape(2) != 3)
        throw std::runtime_error("expected an HxWx3 float RGB array");
    const py::ssize_t H = input.shape(0), W = input.shape(1);
    ArrF out(std::vector<py::ssize_t>{H, W, 3});
    const float* ip = input.data();
    float* op = out.mutable_data();

    // ---- Levels（白/黑电平），输入/输出端点双向 ----
    const float bl = black_level / 100.f, wl = white_level / 100.f;
    const float inB = bl > 0 ? bl * 0.5f : 0.f;
    const float inW = 1.f - (wl > 0 ? wl * 0.5f : 0.f);
    const float outB = bl < 0 ? -bl * 0.5f : 0.f;
    const float outW = 1.f - (wl < 0 ? -wl * 0.5f : 0.f);
    const float inSpan = std::max(1e-4f, inW - inB);
    const bool do_levels = std::fabs(bl) > 1e-4f || std::fabs(wl) > 1e-4f;

    const float hl = highlights / 100.f, sh = shadows / 100.f;
    const bool do_hs = std::fabs(hl) > 1e-4f || std::fabs(sh) > 1e-4f;
    const float ct = contrast / 100.f;
    const bool do_ct = std::fabs(ct) > 1e-4f;
    const float sat = 1.f + saturation / 100.f;
    const bool do_sat = std::fabs(saturation) > 1e-4f;

    // 对比度 S 曲线常数（正对比用 sigmoid；负对比线性降反差）
    const float pivot = 0.5f;
    const float k = 4.f + std::fabs(ct) * 8.f;
    const float sc0 = 1.f / (1.f + std::exp(-k * (0.f - pivot)));
    const float sc1 = 1.f / (1.f + std::exp(-k * (1.f - pivot)));
    const float sc_norm = std::max(1e-6f, sc1 - sc0);

    // 颜色混合器
    const bool do_cm = color_mixer.size() >= 24;
    const float* cm = do_cm ? color_mixer.data() : nullptr;
    // 8 个色相带中心（与主流 HSL 混合器一致）
    static const float band_c[8] = {0.f, 30.f, 60.f, 120.f, 180.f, 240.f, 270.f, 300.f};

    // 自定义色调曲线
    const bool do_curve = curve_active != 0 && tone_curve.size() >= 256;
    const float* curve = do_curve ? tone_curve.data() : nullptr;

    auto apply_curve = [&](float v) {
        float p = clampf(v, 0.f, 1.f) * 255.f;
        int i0 = static_cast<int>(p);
        int i1 = std::min(255, i0 + 1);
        float f = p - i0;
        return curve[i0] * (1.f - f) + curve[i1] * f;
    };

    auto process_rows = [&](py::ssize_t y0, py::ssize_t y1) {
        for (py::ssize_t y = y0; y < y1; ++y) {
            const float* irow = ip + static_cast<size_t>(y) * W * 3;
            float* orow = op + static_cast<size_t>(y) * W * 3;
            for (py::ssize_t x = 0; x < W; ++x) {
                const size_t i = static_cast<size_t>(x) * 3;
                float r = clampf(irow[i], 0.f, 1.f);
                float g = clampf(irow[i + 1], 0.f, 1.f);
                float b = clampf(irow[i + 2], 0.f, 1.f);

                if (do_levels) {
                    r = clampf(outB + (r - inB) / inSpan * (outW - outB), 0.f, 1.f);
                    g = clampf(outB + (g - inB) / inSpan * (outW - outB), 0.f, 1.f);
                    b = clampf(outB + (b - inB) / inSpan * (outW - outB), 0.f, 1.f);
                }
                if (do_hs) {
                    float lum = 0.2126f * r + 0.7152f * g + 0.0722f * b;
                    float hmask = lum * lum, smask = (1.f - lum) * (1.f - lum);
                    float gain = 1.f + hl * 0.5f * hmask + sh * 0.5f * smask;
                    r = clampf(r * gain, 0.f, 1.f);
                    g = clampf(g * gain, 0.f, 1.f);
                    b = clampf(b * gain, 0.f, 1.f);
                }
                if (do_ct) {
                    if (ct > 0.f) {
                        auto sc = [&](float v) {
                            float s = 1.f / (1.f + std::exp(-k * (v - pivot)));
                            float n = (s - sc0) / sc_norm;
                            return v * (1.f - ct) + n * ct;
                        };
                        r = clampf(sc(r), 0.f, 1.f); g = clampf(sc(g), 0.f, 1.f); b = clampf(sc(b), 0.f, 1.f);
                    } else {
                        float f = 1.f + ct;  // ct<0 → 降反差
                        r = clampf(pivot + (r - pivot) * f, 0.f, 1.f);
                        g = clampf(pivot + (g - pivot) * f, 0.f, 1.f);
                        b = clampf(pivot + (b - pivot) * f, 0.f, 1.f);
                    }
                }
                if (do_curve) {
                    r = apply_curve(r); g = apply_curve(g); b = apply_curve(b);
                }
                if (do_sat || do_cm) {
                    float h, s, v;
                    rgb_to_hsv(r, g, b, h, s, v);
                    if (do_sat) s = clampf(s * sat, 0.f, 1.f);
                    if (do_cm) {
                        // 8 色相带高斯权重（归一化），分别施加 H/S/L
                        float wsum = 0.f, w[8];
                        for (int j = 0; j < 8; ++j) {
                            float d = std::fabs(h - band_c[j]);
                            if (d > 180.f) d = 360.f - d;
                            w[j] = std::exp(-(d * d) / (2.f * 30.f * 30.f));
                            wsum += w[j];
                        }
                        if (wsum > 1e-6f) {
                            float dh = 0.f, ds = 0.f, dl = 0.f;
                            for (int j = 0; j < 8; ++j) {
                                float wn = w[j] / wsum;
                                dh += wn * cm[j * 3 + 0];      // [-100,100]
                                ds += wn * cm[j * 3 + 1];
                                dl += wn * cm[j * 3 + 2];
                            }
                            h = std::fmod(h + dh * 0.6f + 360.f, 360.f);  // ±60° 上限
                            s = clampf(s * (1.f + ds / 100.f), 0.f, 1.f);
                            v = clampf(v + dl / 100.f * 0.5f, 0.f, 1.f);
                        }
                    }
                    hsv_to_rgb(h, s, v, r, g, b);
                }

                orow[i] = clampf(r, 0.f, 1.f);
                orow[i + 1] = clampf(g, 0.f, 1.f);
                orow[i + 2] = clampf(b, 0.f, 1.f);
            }
        }
    };

    {
        py::gil_scoped_release release;
        unsigned hw = std::thread::hardware_concurrency();
        py::ssize_t nthreads = static_cast<py::ssize_t>(hw == 0 ? 1u : hw);
        if (nthreads <= 1 || H < 64) {
            process_rows(0, H);
        } else {
            if (nthreads > H) nthreads = H;
            std::vector<std::thread> pool;
            pool.reserve(static_cast<size_t>(nthreads));
            py::ssize_t chunk = (H + nthreads - 1) / nthreads;
            for (py::ssize_t t = 0; t < nthreads; ++t) {
                py::ssize_t a = t * chunk, c = std::min(H, a + chunk);
                if (a >= c) break;
                pool.emplace_back(process_rows, a, c);
            }
            for (auto& th : pool) th.join();
        }
    }
    return out;
}

// 通用全局调整（对应尼康工坊「基本编辑」下的多个二级模块，作用于任意预设之后）：
//   曝光补偿(线性光) → 白平衡(色温/调色) → 颜色分级(3 区 H/C/L) → 颜色混合器(8 带 HSL)
//   → 亮度/对比度/饱和度 → 高光恢复/暗部提升(D-Lighting 风格)。
static ArrF apply_global_adjust(ArrF input,
                                float exposure, float wb_temp, float wb_tint,
                                float brightness, float contrast, float saturation,
                                float highlights, float shadows,
                                py::array_t<float> color_mixer,    // (24,) 8×(H,S,L) [-100,100]
                                py::array_t<float> color_grading) {  // (3,3) 区×(hue0..359,chroma0..100,light-100..100)
    if (input.ndim() != 3 || input.shape(2) != 3)
        throw std::runtime_error("expected an HxWx3 float RGB array");
    const py::ssize_t H = input.shape(0), W = input.shape(1);
    ArrF out(std::vector<py::ssize_t>{H, W, 3});
    const float* ip = input.data();
    float* op = out.mutable_data();

    const float ev = std::pow(2.f, exposure);
    const bool do_exp = std::fabs(exposure) > 1e-3f;
    // 色温：>5200 偏暖(R↑B↓)，<5200 偏冷；色调：+ 偏品红(G↓)
    const float td = (wb_temp - 5200.f) / 5200.f;
    const float tn = wb_tint / 12.f;
    const bool do_wb = std::fabs(td) > 1e-3f || std::fabs(tn) > 1e-3f;
    const float wbr = 1.f + 0.30f * td, wbb = 1.f - 0.30f * td, wbg = 1.f - 0.18f * tn;
    const float br = brightness / 100.f;
    const bool do_br = std::fabs(br) > 1e-3f;
    const float ct = contrast / 100.f;
    const bool do_ct = std::fabs(ct) > 1e-3f;
    const float sat = 1.f + saturation / 100.f;
    const bool do_sat = std::fabs(saturation) > 1e-3f;
    const float hlr = highlights / 100.f;  // 高光恢复(0..1)
    const float shl = shadows / 100.f;      // 暗部提升(0..1)
    const bool do_hs = hlr > 1e-3f || shl > 1e-3f;

    const bool do_cm = color_mixer.size() >= 24;
    const float* cm = do_cm ? color_mixer.data() : nullptr;
    static const float band_c[8] = {0.f, 30.f, 60.f, 120.f, 180.f, 240.f, 270.f, 300.f};
    const bool do_cg = color_grading.size() >= 9;
    const float* cg = do_cg ? color_grading.data() : nullptr;  // [region*3 + {hue,chroma,light}]

    auto process_rows = [&](py::ssize_t y0, py::ssize_t y1) {
        for (py::ssize_t y = y0; y < y1; ++y) {
            const float* irow = ip + static_cast<size_t>(y) * W * 3;
            float* orow = op + static_cast<size_t>(y) * W * 3;
            for (py::ssize_t x = 0; x < W; ++x) {
                const size_t i = static_cast<size_t>(x) * 3;
                float r = clampf(irow[i], 0.f, 1.f), g = clampf(irow[i + 1], 0.f, 1.f), b = clampf(irow[i + 2], 0.f, 1.f);

                if (do_exp || do_wb) {
                    float lr = srgb_to_linear(r), lg = srgb_to_linear(g), lb = srgb_to_linear(b);
                    if (do_exp) { lr *= ev; lg *= ev; lb *= ev; }
                    if (do_wb) { lr *= wbr; lg *= wbg; lb *= wbb; }
                    r = linear_to_srgb(clampf(lr, 0.f, 1.f));
                    g = linear_to_srgb(clampf(lg, 0.f, 1.f));
                    b = linear_to_srgb(clampf(lb, 0.f, 1.f));
                }
                if (do_br) { r = clampf(r + br * 0.5f, 0.f, 1.f); g = clampf(g + br * 0.5f, 0.f, 1.f); b = clampf(b + br * 0.5f, 0.f, 1.f); }
                if (do_ct) {
                    float f = ct > 0.f ? 1.f + ct * 1.5f : 1.f + ct;
                    r = clampf(0.5f + (r - 0.5f) * f, 0.f, 1.f);
                    g = clampf(0.5f + (g - 0.5f) * f, 0.f, 1.f);
                    b = clampf(0.5f + (b - 0.5f) * f, 0.f, 1.f);
                }
                if (do_hs) {
                    float lum = 0.2126f * r + 0.7152f * g + 0.0722f * b;
                    float hw = lum * lum, sw = (1.f - lum) * (1.f - lum);
                    float gain = 1.f - hlr * 0.5f * hw + shl * 0.6f * sw;
                    r = clampf(r * gain, 0.f, 1.f); g = clampf(g * gain, 0.f, 1.f); b = clampf(b * gain, 0.f, 1.f);
                }
                if (do_cg) {
                    float lum = 0.2126f * r + 0.7152f * g + 0.0722f * b;
                    float rw[3] = {(1.f - lum) * (1.f - lum), 4.f * lum * (1.f - lum), lum * lum};  // 阴影/中间/高光
                    for (int rg = 0; rg < 3; ++rg) {
                        float chroma = cg[rg * 3 + 1] / 100.f;
                        float light = cg[rg * 3 + 2] / 100.f;
                        float w = rw[rg];
                        if (chroma > 1e-3f) {
                            float hh = cg[rg * 3 + 0] * 3.14159265f / 180.f;
                            float amt = w * chroma * 0.25f;
                            r = clampf(r + amt * std::cos(hh), 0.f, 1.f);
                            g = clampf(g + amt * std::cos(hh - 2.0944f), 0.f, 1.f);
                            b = clampf(b + amt * std::cos(hh + 2.0944f), 0.f, 1.f);
                        }
                        if (std::fabs(light) > 1e-3f) {
                            float d = w * light * 0.3f;
                            r = clampf(r + d, 0.f, 1.f); g = clampf(g + d, 0.f, 1.f); b = clampf(b + d, 0.f, 1.f);
                        }
                    }
                }
                if (do_sat || do_cm) {
                    float h, s, v;
                    rgb_to_hsv(r, g, b, h, s, v);
                    if (do_sat) s = clampf(s * sat, 0.f, 1.f);
                    if (do_cm) {
                        float wsum = 0.f, w[8];
                        for (int j = 0; j < 8; ++j) {
                            float d = std::fabs(h - band_c[j]);
                            if (d > 180.f) d = 360.f - d;
                            w[j] = std::exp(-(d * d) / (2.f * 30.f * 30.f));
                            wsum += w[j];
                        }
                        if (wsum > 1e-6f) {
                            float dh = 0.f, ds = 0.f, dl = 0.f;
                            for (int j = 0; j < 8; ++j) {
                                float wn = w[j] / wsum;
                                dh += wn * cm[j * 3 + 0]; ds += wn * cm[j * 3 + 1]; dl += wn * cm[j * 3 + 2];
                            }
                            h = std::fmod(h + dh * 0.6f + 360.f, 360.f);
                            s = clampf(s * (1.f + ds / 100.f), 0.f, 1.f);
                            v = clampf(v + dl / 100.f * 0.5f, 0.f, 1.f);
                        }
                    }
                    hsv_to_rgb(h, s, v, r, g, b);
                }
                orow[i] = clampf(r, 0.f, 1.f); orow[i + 1] = clampf(g, 0.f, 1.f); orow[i + 2] = clampf(b, 0.f, 1.f);
            }
        }
    };
    {
        py::gil_scoped_release release;
        unsigned hw = std::thread::hardware_concurrency();
        py::ssize_t nthreads = static_cast<py::ssize_t>(hw == 0 ? 1u : hw);
        if (nthreads <= 1 || H < 64) {
            process_rows(0, H);
        } else {
            if (nthreads > H) nthreads = H;
            std::vector<std::thread> pool;
            pool.reserve(static_cast<size_t>(nthreads));
            py::ssize_t chunk = (H + nthreads - 1) / nthreads;
            for (py::ssize_t t = 0; t < nthreads; ++t) {
                py::ssize_t a = t * chunk, c = std::min(H, a + chunk);
                if (a >= c) break;
                pool.emplace_back(process_rows, a, c);
            }
            for (auto& th : pool) th.join();
        }
    }
    return out;
}

PYBIND11_MODULE(pixpilot_image_engine, m) {
    m.doc() = "PixPilotAI native image engine (C++/pybind11)";
    m.attr("__version__") = "1.0.0";
    m.def("adjust", &adjust, py::arg("img"), py::arg("brightness") = 1.f,
          py::arg("contrast") = 1.f, py::arg("saturation") = 1.f,
          "影调：亮度/对比度/饱和度（对齐 PIL ImageEnhance）");
    m.def("gaussian_blur", &gaussian_blur, py::arg("img"), py::arg("radius"),
          "可分离高斯模糊");
    m.def("unsharp", &unsharp, py::arg("img"), py::arg("amount"), py::arg("radius") = 1.6f,
          "USM 锐化");
    m.def("resize", &resize, py::arg("img"), py::arg("width"), py::arg("height"),
          "双线性缩放");
    m.def("apply_film_look", &apply_film_look, py::arg("img"),
          py::arg("wb_r") = 1.f, py::arg("wb_g") = 1.f, py::arg("wb_b") = 1.f,
          py::arg("exposure") = 0.f, py::arg("black_point") = 0.f,
          py::arg("contrast") = 0.f, py::arg("pivot") = 0.45f,
          py::arg("cg_r") = 1.f, py::arg("cg_g") = 1.f, py::arg("cg_b") = 1.f,
          py::arg("saturation") = 0.f, py::arg("vibrance") = 0.f,
          py::arg("sh_r") = 0.f, py::arg("sh_g") = 0.f, py::arg("sh_b") = 0.f,
          py::arg("hi_r") = 0.f, py::arg("hi_g") = 0.f, py::arg("hi_b") = 0.f,
          py::arg("split") = 0.f,
          "成片风格（相机优化校准）：float RGB[0,1] 单程渲染，线性光曝光/白平衡");
    m.def("apply_picture_control", &apply_picture_control, py::arg("img"),
          py::arg("contrast") = 0.f, py::arg("highlights") = 0.f, py::arg("shadows") = 0.f,
          py::arg("white_level") = 0.f, py::arg("black_level") = 0.f, py::arg("saturation") = 0.f,
          py::arg("color_mixer") = py::array_t<float>(), py::arg("tone_curve") = py::array_t<float>(),
          py::arg("curve_active") = 0,
          "尼康优化校准（Picture Control）：用解析出的真实参数复刻成片");
    m.def("apply_global_adjust", &apply_global_adjust, py::arg("img"),
          py::arg("exposure") = 0.f, py::arg("wb_temp") = 5200.f, py::arg("wb_tint") = 0.f,
          py::arg("brightness") = 0.f, py::arg("contrast") = 0.f, py::arg("saturation") = 0.f,
          py::arg("highlights") = 0.f, py::arg("shadows") = 0.f,
          py::arg("color_mixer") = py::array_t<float>(), py::arg("color_grading") = py::array_t<float>(),
          "通用全局调整（基本编辑二级模块）：曝光/白平衡/颜色分级/颜色混合器/亮度色彩");
}
