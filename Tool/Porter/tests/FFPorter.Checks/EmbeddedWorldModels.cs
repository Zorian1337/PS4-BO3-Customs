using System.Buffers.Binary;
using FFPorter.Core.T7;
using FFPorter.Core.T7.Harness;
using FFPorter.Core.T7.Link;
using FFPorter.Core.T7.Port;
using FFPorter.Core.T7.Port.Converters;
using FFPorter.Core.T7.Streams;

internal static class EmbeddedWorldModels
{
    private const int Root = 64, Instance = Root + T7GfxWorldConverter.WorldSize;
    private const int Model = Instance + 152, ModelEnd = Model + T7XModelConverter.PcModelSize;
    private const int TailSize = 64;

    // Synthetic gfxworld with one static model instance and a trailing array.
    // Uses actual production rewrite and planning, without game files.
    private static (T7PortContext Context, T7Walk.Asset Asset) Make(ulong marker, bool register, bool longSpan)
    {
        bool inline = marker == ulong.MaxValue || marker == ulong.MaxValue - 1;
        int tail = inline ? ModelEnd : Model;
        byte[] zone = new byte[tail + TailSize];
        void U32(int offset, uint value) => BinaryPrimitives.WriteUInt32LittleEndian(zone.AsSpan(offset), value);
        void U64(int offset, ulong value) => BinaryPrimitives.WriteUInt64LittleEndian(zone.AsSpan(offset), value);
        U32(0x20, 1); U64(0x28, ulong.MaxValue);
        U32(48, (uint)T7AssetTypes.GfxWorld); U64(56, ulong.MaxValue);
        U32(Root + 764, 1); U64(Root + 1080, ulong.MaxValue);
        U64(Instance + 88, marker);
        U64(Instance + 120, ulong.MaxValue); U32(Instance + 128, 1);
        zone[tail] = 0x6D;
        var asset = new T7Walk.Asset { Type = T7AssetTypes.GfxWorld, Index = 0, Start = Root, End = zone.Length };
        void Read(int offset, int size) => asset.Reads.Add(new T7Walk.Span(T7WalkKind.Read, offset, size, new T7BlockAddress(1, offset)));
        Read(Root, T7GfxWorldConverter.WorldSize); Read(Instance, 152);
        if (inline)
        {
            zone[Model + 0x178] = 0xA5;
            Read(Model, T7XModelConverter.PcModelSize);
            if (register)
                asset.Registrations.Add(new T7Walk.Registration(T7AssetTypes.XModel, "embedded_model", new T7BlockAddress(1, Model), longSpan ? zone.Length : ModelEnd));
        }
        Read(tail, TailSize);
        asset.Registrations.Add(new T7Walk.Registration(T7AssetTypes.GfxWorld, "synthetic_world", new T7BlockAddress(1, Root), zone.Length));
        var walk = new T7Walk { Platform = "pc", ZoneBytes = zone.Length };
        walk.Assets.Add(asset);
        var context = new T7PortContext
        {
            Pc = new T7WalkIndex("synthetic_world", zone, walk),
            Builder = new T7ZoneBuilder(),
            Donors = new T7DonorLibrary(),
            Log = _ => { },
            Converters = [new T7XModelConverter()],
        };
        return (context, asset);
    }

    public static void Run()
    {
        var converter = new T7GfxWorldConverter();
        foreach (ulong marker in new[] { ulong.MaxValue, ulong.MaxValue - 1 })
        {
            var (context, asset) = Make(marker, true, false);
            var output = new T7OutputAsset();
            bool converted = converter.TryConvert(context, asset, output, out string? reason);
            var modelPiece = output.Main.OfType<T7DataPiece>().SingleOrDefault(p => p.Data.Length == T7XModelConverter.Ps4ModelSize);
            Program.Check(converted && modelPiece != null && modelPiece.Data[0x170] == 0xA5
                && output.Main.OfType<T7CopyPiece>().Any(p => p.FileOffset == ModelEnd && p.Size == TailSize),
                $"embedded XModel marker {marker:x16} converts the PC model and preserves trailing data: {reason}");
            converter.PlanStreams(context, asset, new T7StreamPlan());
            Program.Check(context.Warnings.Count == 0, "world stream planning consumes the exact embedded XModel span");
        }

        var (missing, missingAsset) = Make(ulong.MaxValue, false, false);
        Program.Check(!converter.TryConvert(missing, missingAsset, new T7OutputAsset(), out string? missingReason)
            && missingReason?.Contains("registration", StringComparison.Ordinal) == true,
            "embedded XModel without a matching registration is rejected");
        var (bad, badAsset) = Make(ulong.MaxValue, true, true);
        Program.Check(!converter.TryConvert(bad, badAsset, new T7OutputAsset(), out string? badReason)
            && badReason?.Contains("ends at", StringComparison.Ordinal) == true,
            "embedded XModel cannot consume a different number of reads from its registration");
        var (packed, packedAsset) = Make(1, false, false);
        Program.Check(converter.TryConvert(packed, packedAsset, new T7OutputAsset(), out _),
            "non-inline model references do not consume nested model reads");
    }
}
