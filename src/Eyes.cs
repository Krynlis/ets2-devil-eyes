using System;
using System.IO;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Threading.Tasks;



public partial class Eyes
{
    const int W = 480, H = 96, N = 48, C = 4;
    const int AW = W * 2 * C, AH = H * (N / C);
    const string root = "build/art/";
    static double sat(double x) { return x < 0 ? 0 : x > 1 ? 1 : x; }
    static double pow2(double x) { return x * x; }
    static double gauss(double v) { return v > 4 || v < -4 ? 0 : Math.Exp(-v * v); }
    static double cut(double v) { return sat(.5 + v); }
    static double step(double a, double b, double v) { double t = sat((v - a) / (b - a)); return t * t * (3 - 2 * t); }
    static double ease(double a, double b, double v) { return step(a, b, v); }
    static byte clamp(double v) { return (byte)Math.Max(0, Math.Min(255, (int)(v + .5))); }
    static double lo(double d, double r) { return gauss(Math.Max(d, 0) / r); }
    static double roundbox(double x, double y, double w, double h, double r)
    {
        double u = Math.Abs(x) - w + r, v = Math.Abs(y) - h + r;
        return Math.Sqrt(pow2(Math.Max(u, 0)) + pow2(Math.Max(v, 0))) + Math.Min(Math.Max(u, v), 0) - r;
    }
    static void word(byte[] b, int at, int v) { Buffer.BlockCopy(BitConverter.GetBytes(v), 0, b, at, 4); }
    static double[] gamma = new double[256];
    static double[] srgb = new double[65536];
    public static void Dds(string name, byte[] full, int w, int h)
    {
        using (var str = File.Create(root + name + ".dds"))
        {
            byte[] b = new byte[148];// DDS + DX10 extension, BGRA8 sRGB, two-dimensional and mipmapped.
            word(b, 0, 0x20534444); word(b, 4, 124); word(b, 8, 0x2100f);
            word(b, 76, 32); word(b, 80, 4); word(b, 84, 0x30315844);
            word(b, 108, 0x401008); word(b, 128, 91); word(b, 132, 3); word(b, 140, 1);
            word(b, 12, h); word(b, 16, w); word(b, 20, w * 4);
            int mips = 1; for (int n = Math.Max(w, h); n > 1; n >>= 1) mips++;
            word(b, 28, mips);
            str.Write(b, 0, 148); str.Write(full, 0, full.Length);
            byte[] prev = full;
            for (int m = 1; m < mips; m++)
            {
                int w2 = Math.Max(1, w >> 1), h2 = Math.Max(1, h >> 1);
                byte[] dst = new byte[w2 * h2 * 4];
                for (int y = 0; y < h2; y++) for (int x = 0; x < w2; x++)
                {
                    int i = (y * 2 * w + x * 2) * 4, j = (y * w2 + x) * 4;
                    int a = i, b2 = i + (w > 1 ? 4 : 0), c = i + (h > 1 ? 4 * w : 0), d = c + (w > 1 ? 4 : 0);
                    for (int k = 0; k < 3; k++)
                    {
                        double l = (gamma[prev[a + k]] + gamma[prev[b2 + k]] + gamma[prev[c + k]] + gamma[prev[d + k]]) * .25;
                        dst[j + k] = clamp(srgb[(int)(l * 65535 + .5)]);
                    }
                    dst[j + 3] = (byte)((prev[a + 3] + prev[b2 + 3] + prev[c + 3] + prev[d + 3] + 2) / 4);
                }
                str.Write(dst, 0, dst.Length); w = w2; h = h2; prev = dst;
            }
        }
    }
    static void SavePng(string name, byte[] a, int w, int h)
    {
        using (var bm = new Bitmap(w, h, PixelFormat.Format32bppArgb))
        {
            var r = new Rectangle(0, 0, w, h);
            var p = bm.LockBits(r, ImageLockMode.WriteOnly, bm.PixelFormat);
            Marshal.Copy(a, 0, p.Scan0, a.Length); bm.UnlockBits(p);
            bm.Save("art/" + name + ".png", ImageFormat.Png);
        }
    }

    static double tint(int c, byte value)
    {
        return srgb[(int)(gamma[value] * gamma[c] * 65535 + .5)];
    }
    static void Board(double x, double y, out double face, out double dot, out double alpha)
    {
        double a = Math.Min(x, W - x), b = Math.Min(y, H - y);
        double d = roundbox(x - W / 2.0, y - H / 2.0, W / 2.0 - 1.6, H / 2.0 - 1.6, 5.4);
        alpha = cut(-d);
        double border = gauss((d + 1.4) / .56);
        face = 5 + 4 * (1.0 - y / H) + border * (20 + 25 * step(6, 1, y) + 9 * step(24, 0, a));
        double core = roundbox(x - W / 2.0, y - H / 2.0, W / 2.0 - 22, H / 2.0 - 5.0, 2.4);
        if (core < 0)
        {
            face = 7.8 + 3.4 * pow2(1 - y / H) + 1.4 * gauss((y - 10) / 11);
            double dx = Math.Abs((x + 1.5) % 7.5 - 3.75), dy = Math.Abs((y + .75) % 7.5 - 3.75);
            double r = Math.Sqrt(dx * dx + dy * dy);
            dot = gauss(r / 1.35);
            face += dot * 27 + gauss((r - 1.8) / .5) * 5 - 4 * gauss((r - 2.6) / .60);
            if (core > -2.0) face *= .57;
        }
        else
        {
            dot = 0;
            face += gauss((core - .5) / .42) * (14 + 12 * (1 - y / H));
            if (a > 3.5 && b > 3.8)
            {
                face += 6 + 14 * gauss((a - 5.0) / .8) + 9 * gauss((a - 19.4) / .65);
                if (b > 17 && a < 18)
                {
                    double rib = roundbox(a - 12, (y - 16) % 8 - 4, 5.2, 1.42, .8);
                    face += 23 * cut(-rib) + 20 * cut(-rib) * step(4, 2, (y - 16) % 8);
                    face -= 6 * gauss((rib - .8) / .6);
                }
                double dx = a - 12, dy = b - 10;
                double r = Math.Sqrt(dx * dx + dy * dy);
                if (r < 5)
                {
                    face = 8 + 56 * gauss((r - 3.1) / .48) + 36 * cut(2.4 - r) + 16 * gauss((dy + 2) / .7);
                    if (Math.Abs(dx + .55 * dy) < .6 && r < 2.1) face = 10;
                }
            }
        }
    }
    static void Shade(double x, double y, double shift, double down, double closed, int dir,
                      out double gray, out double R, out double G, out double B, out double alpha)
    {
        double face, led; Board(x, y, out face, out led, out alpha);
        // One coordinate system per eye, from the ear to the bridge of the nose.
        double u = (x - 43) / 398.0, t = sat(u);
        double top = 15.0 + 15 * t + 21 * t * t + 1.6 * Math.Sin(3.14 * t);
        double bot = top + Math.Pow(1 - t, .80) * (55 + 32 * t) * Math.Sqrt(1 - pow2(1 - Math.Min(t * 2.7, 1)) * .24);
        bot -= 7 * gauss(t / .097);
        double corner = Math.Max(0, 1.0 - t / .060);
        double curve = 1 - Math.Sqrt(Math.Max(0, 1 - corner * corner));
        top += 17 * curve;
        bot -= 23.6 * curve;
        double closeLine = bot - 3.4 + 3.5 * gauss(t / .16);
        double cap = 6.4 * step(1.0, .90, t);
        top = top * (1 - closed) + (closeLine - cap * .5) * closed;
        bot = bot * (1 - closed) + (closeLine + cap * .5) * closed;
        double edge = Math.Max(Math.Max(top - y, y - bot), Math.Max(43.0 - x, x - 441.0));
        double cx = 43.0 + 398 * .596 + dir * shift;
        double jt = (cx - 43) / 398.0;
        double cy = 15.0 + 15 * jt + 21 * jt * jt + 1.6 * Math.Sin(3.14 * jt) - 2.5 + down;
        double pupil = (Math.Sqrt(pow2((x - cx) * .873) + pow2(y - cy)) - 19.5) * (1 - closed) + 80 * closed;
        double d = Math.Max(edge, -pupil);
        double f = sat(.5 - d);
        double bloom = (1 - .40 * closed);
        double e0 = Math.Sqrt(pow2(Math.Max(x - 441, Math.Max(43 - x, 0))) + pow2(Math.Max(0, Math.Max(top - y, y - bot))));
        if (x < 98)
        {
            double w = (1 - closed) * step(98, 49, x);
            e0 = Math.Max(0, Math.Sqrt(pow2((x - 68) * .88) + pow2((y - 37) * .90)) - 20) * w + (1 - w) * e0;
        }
        double aura = (.135 * lo(e0, 52) + .34 * lo(e0, 23) + .39 * lo(e0, 8.5) + .35 * lo(e0, 2.5)) * bloom;
        aura *= 1 - .94 * step(5, -6, pupil);
        double grid = .93 + .07 * led;
        double hue = sat(.95 * lo(d, 2) + aura);
        double inner = step(-.4, -7.7, d);
        double lamp = sat(hue * .92 + .16 * f);
        double glow = (.95 + led * .05);
        gray = face * (1 - hue * .91) + 267 * lamp * (grid + (.025 * inner)) * (1 - .05 * closed) + led * 12 * lamp;
        // The secondary colour warms the central diodes, leaving a red corona around them.
        R = face * (1 - hue * .86) + 258 * lamp * glow;
        G = face * (1 - hue * .97) + 235 * inner * grid + 34 * step(1.0, -3.0, d) + 6 * aura;
        B = face * 1.12 * (1 - hue * .80) + 10 * aura + 44 * inner * inner * grid;
    }
    // Both halves of a frame use the same pupil displacement and blink curve.
    static void Render(int frame, byte[] gray, byte[] gold)
    {
        double shift = 64 * ease(7, 10, frame) - 129 * ease(14, 18, frame) + 65 * ease(22, 25, frame);
        double down = 14.5 * (ease(26, 28, frame) - ease(31, 33, frame));
        double closed = ease(35, 37, frame) - ease(38, 40, frame);
        int x0 = frame % C * 2 * W, y0 = frame / C * H;
        for (int dir = 0; dir <= 1; dir++) for (int y = 0; y < H; y++) for (int x = 0; x < W; x++)
        {
            double a = 0, gv = 0, r = 0, g = 0, b = 0;
            for (int j = 0; j < 2; j++) for (int i = 0; i < 2; i++)
            {
                double px = x + .25 + .5 * i;
                double A, GS, R, G, B;
                Shade(dir == 0 ? px : W - px, y + .25 + .5 * j, shift, down, closed, dir == 0 ? 1 : -1, out GS, out R, out G, out B, out A);
                gv += GS; r += R; g += G; b += B; a += A;
            }
            int q = ((y0 + y) * AW + x0 + x + dir * W) * 4;
            gray[q] = gray[q + 1] = gray[q + 2] = clamp(gv * .25);
            gold[q] = clamp(b * .25); gold[q + 1] = clamp(g * .25); gold[q + 2] = clamp(r * .25);
            gold[q + 3] = gray[q + 3] = clamp(a * 63.75);
        }
    }
    static byte[] Img(byte[] gray, byte[] gold, int frame, int r, int g, int b, bool dual, int gap)
    {
        byte[] pixels = new byte[(2 * W + gap) * H * 4];
        int x0 = frame % C * 2 * W, y0 = frame / C * H;
        for (int y = 0; y < H; y++) for (int x = 0; x < 2 * W; x++)
        {
            int q = ((y0 + y) * AW + x0 + x) * 4;
            int t = (y * (2 * W + gap) + x + (x >= W ? gap : 0)) * 4;
            if (dual) Buffer.BlockCopy(gold, q, pixels, t, 4);
            else
            {
                pixels[t] = clamp(tint(b, gray[q])); pixels[t + 1] = clamp(tint(g, gray[q + 1])); pixels[t + 2] = clamp(tint(r, gray[q + 2])); pixels[t + 3] = gray[q + 3];
            }
        }
        return pixels;
    }
    static void Icon(byte[] preview, int side, string name)
    {
        int w = 256, h = 128;
        byte[] icon = new byte[w * h * 4];
        for (int y = 0; y < H / 2; y++) for (int x = 0; x < W / 2; x++)
        {
            int t = 4 * ((y + 40) * w + x + 8);
            int i = 4 * (y * 2 * 2 * W + x * 2 + side * W);
            for (int b = 0; b < 4; b++) icon[t + b] = (byte)((preview[i + b] + preview[i + b + 4] + preview[i + b + W * 8] + preview[i + b + W * 8 + 4] + 2) / 4);
        }
        Dds(name, icon, w, h);
    }
    public static void Main(string[] args)
    {
        for (int i = 0; i < 256; i++) { double f = i / 255.0; gamma[i] = f <= .04045 ? f / 12.92 : Math.Pow((f + .055) / 1.055, 2.4); }
        for (int i = 0; i < 65536; i++) { double f = i / 65535.0; srgb[i] = 255 * (f <= .0031308 ? 12.92 * f : 1.055 * Math.Pow(f, 1 / 2.4) - .055); }
        byte[] gray = new byte[AW * AH * 4], gold = new byte[gray.Length];
        Directory.CreateDirectory(root);
        Directory.CreateDirectory("docs/colors");
        if (Array.IndexOf(args, "--render") >= 0)
        {
            Parallel.For(0, N, new ParallelOptions { MaxDegreeOfParallelism = 6 }, i => Render(i, gray, gold));
            SavePng("neutral", gray, AW, AH);
            SavePng("fire", gold, AW, AH);
        }
        else
        {
            ReadAtlas("neutral", gray);
            ReadAtlas("fire", gold);
        }
        Dds("neutral", gray, AW, AH);
        Dds("fire", gold, AW, AH);
        Housing();
        int idx = 0;
        foreach (string line in File.ReadAllLines("art/palette.txt"))
        {
            string[] fields = line.Split('|');
            int rgb = Convert.ToInt32(fields[0], 16);
            byte[] sample = Img(gray, gold, 0, rgb >> 16, (rgb >> 8) & 255, rgb & 255, idx == 1, 0);
            string id = "kde" + (idx + 1).ToString("00");
            Icon(sample, 0, id + "_l");
            Icon(sample, 1, id + "_r");
            if (idx == 1) Cover(Img(gray, gold, 0, 0, 0, 0, true, 48));
            Preview.Write("docs/colors/" + fields[1] + ".gif", rgb, idx == 1);
            idx++;
        }
        Tickers();
    }
    // Opaque matte graphite. Recessed screws and a molded lip are the only
    // details visible to the driver, with no text, emitters or LED grid.
    static void Housing()
    {
        var face = new byte[W * H * 4];
        for (int y=0; y<H; y++)
        for (int x=0; x<W; x++)
        {
            double a=Math.Min(x+0.5,W-x-0.5), b=Math.Min(y+0.5,H-y-0.5);
            double edge=Math.Min(a,b);
            double level=23 + 3.0*(1.0-y/(double)H) + 10*gauss((edge-1.6)/1.1)
                        - 9*gauss((edge-5.0)/0.9) + 4*gauss((edge-6.5)/1.1);
            double r=Math.Sqrt(pow2(a-13.0)+pow2(b-12.0));
            if (r<5.0)
            {
                level=13 + 19*gauss((r-3.1)/0.7);
                if (r<2.2 && Math.Abs(a+b-25)<1.3) level=6;
            }
            int i=4*(y*W+x);
            face[i]=clamp(level+3);
            face[i+1]=clamp(level+1);
            face[i+2]=clamp(level);
            face[i+3]=255;
        }
        Dds("housing", face, W, H);
    }

    static void ReadAtlas(string name, byte[] pixels)
    {
        using (var bm = new Bitmap("art/" + name + ".png"))
        {
            if (bm.Width != AW || bm.Height != AH) throw new InvalidDataException("Expected 3840 x 1152 atlas.");
            var data = bm.LockBits(new Rectangle(0, 0, AW, AH), ImageLockMode.ReadOnly, PixelFormat.Format32bppArgb);
            Marshal.Copy(data.Scan0, pixels, 0, pixels.Length);
            bm.UnlockBits(data);
        }
    }
    static void Cover(byte[] sample)
    {
        using (var cover = new Bitmap(276, 162))
        using (var boards = new Bitmap(1008, 96, PixelFormat.Format32bppArgb))
        using (var g = Graphics.FromImage(cover))
        using (var title = new Font("Arial", 33, FontStyle.Bold | FontStyle.Italic, GraphicsUnit.Pixel))
        using (var small = new Font("Arial", 11, FontStyle.Bold, GraphicsUnit.Pixel))
        using (var accent = new SolidBrush(Color.FromArgb(255, 87, 56)))
        using (var dim = new SolidBrush(Color.FromArgb(187, 188, 198)))
        using (var bg = new System.Drawing.Drawing2D.LinearGradientBrush(new Rectangle(0, 0, 276, 162), Color.FromArgb(26, 26, 34), Color.FromArgb(9, 8, 12), 90f))
        {
            var data = boards.LockBits(new Rectangle(0, 0, 1008, 96), ImageLockMode.WriteOnly, boards.PixelFormat);
            Marshal.Copy(sample, 0, data.Scan0, sample.Length);
            boards.UnlockBits(data);
            g.FillRectangle(bg, 0, 0, 276, 162);
            g.TextRenderingHint = System.Drawing.Text.TextRenderingHint.AntiAliasGridFit;
            g.InterpolationMode = System.Drawing.Drawing2D.InterpolationMode.HighQualityBicubic;
            g.DrawString("K R Y N L I S", small, accent, 14, 12);
            g.DrawString("1.0.0.6", small, dim, 224, 12);
            g.DrawString("DEVIL EYES", title, Brushes.White, 11, 32);
            g.DrawImage(boards, new Rectangle(12, 82, 252, 24));
            g.FillRectangle(accent, 16, 130, 4, 13);
            g.DrawString("20 COLORS   /   3 RED MESSAGES", small, dim, 26, 130);
            cover.Save(root + "mod_icon.jpg", ImageFormat.Jpeg);
        }
    }
}
