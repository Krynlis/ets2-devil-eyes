// Author: Krynlis | https://github.com/sponsors/Krynlis/
// Build-time renderer for the three independent, red windshield tickers.
using System;
using System.IO;
using System.Collections.Generic;

public partial class Eyes
{
    const int Columns = 44, Pitch = 10;
    // Board pitch is 850 mm / 48. Include both 2-column bezels and the 80 mm gap.
    static readonly int Blind = 4+(int)Math.Round(80.0*48/850);
    const string Chars = "ADEHILMOPRSTUXY-!";
    // Seven five-bit rows per character. Empty side bearings are trimmed.
    static readonly string[] FontRows = {
        "0e11111f111111", "1e11111111111e", "1f10101e10101f", "1111111f111111",
        "0e04040404040e", "1010101010101f", "111b1515111111", "0e11111111110e",
        "1e11111e101010", "1e11111e141211", "0f10100e01011e", "1f040404040404",
        "1111111111110e", "11110a040a1111", "11110a04040404", "0000001f000000",
        "04040404040004"
    };

    static byte[] Compose(string text, int frames)
    {
        var strip = new List<byte>();
        foreach (char ch in text)
        {
            if (ch == ' ') { strip.AddRange(new byte[4]); continue; }
            int id = Chars.IndexOf(ch);
            if (id < 0) throw new InvalidDataException("Unknown character " + ch);
            var col = new byte[5];
            for (int y=0; y<7; ++y)
            {
                int bits = Convert.ToInt32(FontRows[id].Substring(2*y, 2), 16);
                for (int x=0; x<5; ++x)
                    if ((bits & (16 >> x)) != 0) col[x] |= (byte)(1<<y);
            }
            int from = Array.FindIndex(col, v => v!=0), to = Array.FindLastIndex(col, v => v!=0);
            for (int x=from; x<=to; ++x) strip.Add(col[x]);
            strip.Add(0);
        }
        if (strip.Count <= Columns || frames%4!=0 || frames<2*Columns+Blind || frames-strip.Count < 6)
            throw new InvalidDataException("Invalid ticker width or inter-message gap.");
        Console.WriteLine("{0} / {1} LED columns / {2} frames",text,strip.Count-1,frames);
        while (strip.Count < frames) strip.Add(0);
        return strip.ToArray();
    }

    static void Tickers()
    {
        Directory.CreateDirectory("docs/messages");
        foreach (string line in File.ReadAllLines("art/messages.txt"))
        {
            string[] parts=line.Split('|');
            string code=parts[0];
            int frames=int.Parse(parts[1]);
            byte[] strip=Compose(parts[2], frames);
            var atlas=new byte[W*H*2*frames*4];
            var pair=new byte[W*H*2*4];
            // Pixel art stays fixed to the LED matrix. Move exactly one column
            // per frame, including the transition from the final frame to zero.
            for (int y=0; y<H; ++y) for (int x=0; x<W; ++x)
            {
                double level,dot,alpha;
                Board(x+.5,y+.5,out level,out dot,out alpha);
                bool matrix = x>=20 && x<460 && y>=13 && y<83;
                int col = (x-20)/Pitch, row=(y-13)/Pitch;
                double r = Math.Sqrt(pow2((x-20)%Pitch-4.5)+pow2((y-13)%Pitch-4.5));
                if (matrix) level = 7 + 16*gauss(r/2.5);
                byte housing = clamp(level), a = clamp(alpha*255);
                byte lit = clamp(225*cut(3.65-r) + 115*gauss(r/4.5) + 23);
                for (int f=0; f<frames; ++f) for(int side=0;side<2;++side)
                {
                    // The missing columns travel behind the bezels and windshield gap.
                    bool on = matrix && (strip[(f+side*(Columns+Blind)+col)%frames] & (1<<row))!=0;
                    int i = 4*((f/4*H+y)*8*W+(2*(f%4)+side)*W+x);
                    atlas[i] = atlas[i+1] = on ? (byte)0 : housing;
                    atlas[i+2] = on ? lit : housing;
                    atlas[i+3] = a;
                    if (f==0) Buffer.BlockCopy(atlas,i,pair,4*(2*W*y+side*W+x),4);
                }
            }
            Dds(code,atlas,W*8,H*(frames/4));
            Icon(pair,0,code+"_icon");
            Preview.Ticker("docs/messages/"+code+".gif",PackSign(code),frames);
        }
    }
}
