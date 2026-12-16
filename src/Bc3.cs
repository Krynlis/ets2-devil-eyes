// Author: Krynlis. BC3 compressor for our dark neutral housings and red LEDs.
// The red channel is also the brightness axis in this limited palette.
using System;
using System.IO;

public partial class Eyes
{
    static int Channel565(byte[] b, int i) {
        return ((b[i+2]*31+127)/255<<11) | ((b[i+1]*63+127)/255<<5) | (b[i]*31+127)/255;
    }

    static void EndPoint(int c, int[,] colors, int k)
    {
        colors[k,0]=(c&31)*255/31;
        colors[k,1]=((c>>5)&63)*255/63;
        colors[k,2]=((c>>11)&31)*255/31;
    }

    // Encode all existing mip levels without changing the linear-light filtering.
    // Reconstruct mip zero for the gallery from the actual palette indices.
    static byte[] PackSign(string name)
    {
        string file = root + name + ".dds";
        byte[] raw = File.ReadAllBytes(file);
        int height = BitConverter.ToInt32(raw,12), width = BitConverter.ToInt32(raw,16);
        int levels = BitConverter.ToInt32(raw,28);
        int input = 148 + width*height*4;
        width/=2; height/=2; levels--;
        var preview = new byte[width*height*4];
        word(raw,8,0xa1007); // LINEARSIZE instead of PITCH
        word(raw,12,height); word(raw,16,width); word(raw,20,width*height);
        word(raw,28,levels); word(raw,128,78); // DXGI_FORMAT_BC3_UNORM_SRGB
        var px = new int[16]; var alpha = new int[8]; var colors = new int[4,3];
        using (var stream = new BinaryWriter(File.Create(file)))
        {
            stream.Write(raw,0,148);
            for (int mip=0; mip<levels; mip++)
            {
                for (int y=0;y<height;y+=4) for (int x=0;x<width;x+=4)
                {
                    int low=-1,high=-1;
                    alpha[0]=0; alpha[1]=255;
                    for (int j=0;j<16;j++)
                    {
                        int offset=Math.Min(height-1,y+j/4)*width+Math.Min(width-1,x+j%4);
                        int i=px[j]=input+offset*4;
                        if(low<0 || raw[i+2]<raw[low+2]) low=i;
                        if(high<0 || raw[i+2]>raw[high+2]) high=i;
                        alpha[0]=Math.Max(alpha[0],(int)raw[i+3]);
                        alpha[1]=Math.Min(alpha[1],(int)raw[i+3]);
                    }
                    int c0=Channel565(raw,high), c1=Channel565(raw,low);
                    EndPoint(c0,colors,0); EndPoint(c1,colors,1);
                    for(int t=0;t<3;t++)
                    {
                        colors[2,t]=(2*colors[0,t]+colors[1,t])/3;
                        colors[3,t]=(colors[0,t]+2*colors[1,t])/3;
                    }
                    for(int k=2;k<8;k++) alpha[k]=((8-k)*alpha[0]+(k-1)*alpha[1])/7;
                    ulong mask=(ulong)(alpha[0]+(alpha[1]<<8));
                    uint bits=0;
                    for(int j=0;j<16;j++)
                    {
                        int i=px[j], a=0, c=0, best=Int32.MaxValue;
                        for(int k=0;k<4;k++)
                        {
                            int db=raw[i]-colors[k,0], dg=raw[i+1]-colors[k,1], dr=raw[i+2]-colors[k,2];
                            int err=db*db+dg*dg+dr*dr;
                            if(err<best){best=err;c=k;}
                        }
                        if(alpha[0]!=alpha[1]) for(int k=1;k<8;k++)
                            if(Math.Abs(raw[i+3]-alpha[k])<Math.Abs(raw[i+3]-alpha[a])) a=k;
                        mask |= ((ulong)(uint)a)<<(16+3*j);
                        bits |= ((uint)c)<<(2*j);
                        if(mip==0)
                        {
                            for(int t=0;t<3;t++) preview[i-input+t]=(byte)colors[c,t];
                            preview[i-input+3]=(byte)alpha[a];
                        }
                    }
                    stream.Write(mask); stream.Write((ushort)c0); stream.Write((ushort)c1); stream.Write(bits);
                }
                input+=width*height*4;
                width=Math.Max(1,width/2);height=Math.Max(1,height/2);
            }
        }
        if(input!=raw.Length) throw new InvalidDataException("DDS mip bounds");
        return preview;
    }
}
