using System;
using System.IO;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Collections.Generic;
class Preview
{
    static int W = 528, H = 72;
    static int ByteC(double x) { return (int)Math.Max(0, Math.Min(255, Math.Round(x))); }
    static double linear(double x) { return x < .04045 ? x / 12.92 : Math.Pow((x + .055) / 1.055, 2.4); }
    static int enc(double x) { return ByteC(255 * (x < .0031308 ? x * 12.92 : 1.055 * Math.Pow(x, 1 / 2.4) - .055)); }
    static int mul(double x, double y) { return enc(linear(x / 255) * linear(y / 255)); }

    static byte[] gray = File.ReadAllBytes("build/art/neutral.dds");
    static byte[] fire = File.ReadAllBytes("build/art/fire.dds");
    static byte[] pixels = new byte[W * H];
    static int[] pal = new int[256];
    static void Palette(int tint, bool dual)
    {
        pal[0] = 0x14161b;
        if (dual)
        {
            for (int i = 1; i < 80; i++) pal[i] = (i * 3 << 16) + (Math.Min(i, 14) * 256) + Math.Min(i, 18);
            for (int i = 80; i < 204; i++)
            {
                int g = (i - 80) * 255 / 123;
                pal[i] = 0xff0000 + g * 256 + 8 + (int)(Math.Pow(g / 255.0, 2.0) * 37);
            }
            for (int i = 0; i < 52; i++) pal[204 + i] = 0x10101 * i;
        }
        else
        {
            for (int i = 1; i <= 255; i++)
            {
                int v = (i - 1) * 255 / 254;
                pal[i] = mul(tint >> 16, v) * 65536 + mul((tint >> 8) & 255, v) * 256 + mul(tint & 255, v);
            }
        }
    }
    static int best(int col)
    {
        int pick = 1, score = int.MaxValue;
        for (int j = 1; j < 256; j++)
        {
            int a = (col >> 16) - (pal[j] >> 16), b = ((col >> 8) & 255) - ((pal[j] >> 8) & 255), c = (col & 255) - (pal[j] & 255);
            int s = a * a + b * b + c * c;
            if (s < score) { score = s; pick = j; }
        }
        return pick;
    }

    static int sample(byte[] src, int q)
    {
        const int stride = 3840 * 4;
        return (src[q] + src[q + 4] + src[q + stride] + src[q + stride + 4] + 2) / 4;
    }
    static byte[] make(int frame, bool dual, Dictionary<int, byte> lut)
    {
        byte[] result = new byte[W * H];
        byte[] src = dual ? fire : gray;
        for (int j = 0; j < 48; j++) for (int x = 0; x < 480; x++)
        {
            int q = 148 + ((frame / 4 * 96 + j * 2) * 3840 + frame % 4 * 960 + x * 2) * 4;
            int t = (j + 12) * W + x + (x < 240 ? 12 : 36);
            if (sample(src, q + 3) < 128) continue;
            if (dual)
            {
                int co = sample(src, q) + (sample(src, q + 1) << 8) + (sample(src, q + 2) << 16); byte idx;
                if (!lut.TryGetValue(co, out idx)) { idx = (byte)best(co); lut.Add(co, idx); }
                result[t] = idx;
            }
            else result[t] = (byte)(1 + (sample(src, q) * 254 + 127) / 255);
        }
        return result;
    }
    static void gifFrame(BinaryWriter writer, bool first, int delay)
    {
        using (var bm = new Bitmap(W, H, PixelFormat.Format8bppIndexed))
        {
            var p = bm.Palette;
            for (int j = 0; j < 256; j++) p.Entries[j] = Color.FromArgb((int)(0xff000000u | (uint)pal[j]));
            bm.Palette = p; var r = new Rectangle(0, 0, W, H);
            var pin = bm.LockBits(r, ImageLockMode.WriteOnly, bm.PixelFormat);
            Marshal.Copy(pixels, 0, pin.Scan0, pixels.Length); bm.UnlockBits(pin);
            var tmp = new MemoryStream(); bm.Save(tmp, ImageFormat.Gif); byte[] b = tmp.ToArray();
            int nb = 3 * (2 << (b[10] & 7)), off = 13 + nb;
            if (nb != 768 || b[off] != 44) throw new IOException("unexpected GIF format " + nb + " " + b[off]);
            if (first)
            {
                b[4] = 57; writer.Write(b, 0, off);
                writer.Write(new byte[] { 33, 255, 11 }); writer.Write(System.Text.Encoding.ASCII.GetBytes("NETSCAPE2.0")); writer.Write(new byte[] { 3, 1, 0, 0, 0 });
            }
            writer.Write(new byte[] { 33, 249, 4, 4, (byte)(delay & 255), (byte)(delay >> 8), 0, 0 });
            writer.Write(b, off, 9); writer.Write((byte)(0x87 | (b[off + 9] & 0x40)));
            writer.Write(b, 13, 768); writer.Write(b, off + 10, b.Length - off - 11);
        }
    }

    // Encode the actual LED atlas at the same 12 fps as its ETS2 material.
    public static void Ticker(string output, byte[] atlas, int frames)
    {
        W = 528; H = 72;
        pixels = new byte[W*H];
        pal[0] = 0x14161b;
        for (int i=1; i<=63; ++i) pal[i] = 0x10101*(i-1);
        for (int i=64; i<=255; ++i) pal[i] = ((i-64)*255/191)<<16;
        using (var bw = new BinaryWriter(File.Create(output)))
        {
            for (int f=0; f<frames; ++f)
            {
                // Start the preview with lit pixels on both boards.
                int phase = (f + frames - 20) % frames;
                for (int y=0; y<48; ++y) for (int x=0; x<480; ++x)
                {
                    int i=4*((phase/4*48+y)*1920+phase%4*480+x);
                    byte r=atlas[i+2];
                    int pos=(y+12)*W+x+(x<240 ? 12 : 36);
                    pixels[pos]=(byte)(atlas[i+3]<128 ? 0 :
                        r<=atlas[i]+10 ? Math.Min(63,1+r) : 64+r*191/255);
                }
                gifFrame(bw, f==0, (f+1)*100/12-f*100/12);
            }
            bw.Write((byte)59);
        }
    }

    // Merge repeated frames and round timestamps, keeping the whole cycle exactly six seconds long.
    public static void Write(string output, int tint, bool dual)
    {
        Palette(tint, dual);
        var cache = new Dictionary<int, byte>();
        int count = 0, start = 0;
        using (var bw = new BinaryWriter(File.Create(output)))
        {
            pixels = make(0, dual, cache);
            for (int k = 1; k <= 48; k++)
            {
                byte[] next = k < 48 ? make(k, dual, cache) : null;
                if (next != null && System.Linq.Enumerable.SequenceEqual(pixels, next)) continue;
                gifFrame(bw, count == 0, k * 100 / 8 - start * 100 / 8);
                start = k; count++; pixels = next;
            }
            bw.Write((byte)59);
        }
        using (var img = Image.FromFile(output))
        {
            if (img.GetFrameCount(FrameDimension.Time) != count || count < 2) throw new IOException("Missing animation in " + output);
        }
    }
}
