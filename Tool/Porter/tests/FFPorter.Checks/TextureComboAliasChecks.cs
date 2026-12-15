using System.Buffers.Binary;
using System.Reflection;
using System.Text;
using FFPorter.Core.T7;
using FFPorter.Core.T7.Harness;
using FFPorter.Core.T7.Link;
using FFPorter.Core.T7.Port;
using FFPorter.Core.T7.Port.Converters;

internal static class TextureComboAliasChecks
{
    private const string Name = "synthetic_alias_tech";
    private static readonly T7BlockAddress Slot = new(3, 0x1000);

    // Exercise Job.Assets with real converters and a minimal in-memory PC walk.
    // A synthetic pointer payload exercises the linker without distributing a map.
    private static T7ZonePort.Job Assemble(bool equivalent, bool broken, out T7ZoneBuilder builder)
    {
        var zone = new byte[2048];
        void U32(int at, uint value) => BinaryPrimitives.WriteUInt32LittleEndian(zone.AsSpan(at), value);
        void U64(int at, ulong value) => BinaryPrimitives.WriteUInt64LittleEndian(zone.AsSpan(at), value);
        int count = equivalent ? 3 : 2;
        U32(32, (uint)count); U64(40, ulong.MaxValue);
        var walk = new T7Walk { Platform = "pc", ZoneBytes = zone.Length };
        int at = 48 + 16 * count;
        T7Walk.Asset Start(int type)
        {
            int index = walk.Assets.Count;
            U32(48 + 16 * index, (uint)type); U64(56 + 16 * index, ulong.MaxValue);
            var asset = new T7Walk.Asset { Index = index, Type = type, Start = at };
            walk.Assets.Add(asset);
            return asset;
        }
        T7BlockAddress Read(T7Walk.Asset asset, int length, T7WalkKind kind = T7WalkKind.Read)
        {
            var address = new T7BlockAddress(1, at);
            asset.Reads.Add(new T7Walk.Span(kind, at, length, address));
            at += length;
            return address;
        }
        T7BlockAddress Technique(T7Walk.Asset asset, string name, bool bad = false)
        {
            U64(at, ulong.MaxValue);
            if (bad) U64(at + 16, 1);
            var address = Read(asset, T7TechsetConverter.HeaderSize);
            byte[] bytes = Encoding.ASCII.GetBytes(name + "\0");
            bytes.CopyTo(zone, at);
            Read(asset, bytes.Length, T7WalkKind.String);
            asset.Registrations.Add(new T7Walk.Registration(T7AssetTypes.TechniqueSet, name, address, at));
            return address;
        }
        var combo = Start(T7AssetTypes.TextureCombo);
        var root = Read(combo, 128);
        var tech = Technique(combo, Name, broken);
        combo.AliasSlots.Add((Slot, tech, 0));
        Technique(combo, "unused_alias_tech");
        combo.End = at;
        combo.Registrations.Add(new T7Walk.Registration(combo.Type, "synthetic_combo", root, at));

        var reference = Start(T7AssetTypes.RawFile);
        U64(at, Slot.Packed); U64(at + 8, Slot.Packed);
        walk.Pointers.Add(new T7Walk.PointerField(at, T7PointerKind.PackedAlias, Slot));
        walk.Pointers.Add(new T7Walk.PointerField(at + 8, T7PointerKind.PackedAlias, Slot));
        var refHeader = Read(reference, 16);
        reference.End = at;
        reference.Registrations.Add(new T7Walk.Registration(reference.Type, "synthetic_ref", refHeader, at));
        if (equivalent)
        {
            var existing = Start(T7AssetTypes.TechniqueSet);
            Technique(existing, Name);
            existing.End = at;
        }

        var pc = new T7WalkIndex("synthetic_combo_alias", zone, walk);
        var donors = new T7DonorLibrary();
        builder = new T7ZoneBuilder { OutputName = T7Names.ToPs4 };
        List<IT7AssetConverter> converters = [new T7CopyConverter(), new T7ImageConverter(), new T7TechsetConverter()];
        int[] indexes = Enumerable.Range(0, count).ToArray();
        var context = new T7PortContext { Pc = pc, Builder = builder, Donors = donors, Log = _ => { }, Converters = converters, OutputIndexOfPc = indexes };
        context.Fallouts.AddRange(T7TextureComboFallout.Compute(pc));
        foreach (var fallout in context.Fallouts)
            builder.NullFields.UnionWith(fallout.NullFields.Select(f => (pc, f)));
        var job = new T7ZonePort.Job(new T7ZonePortOptions {
            PcFastFile = "synthetic_combo_alias.ff", OutputFastFile = "synthetic_output.ff",
            WorkDirectory = ".", Ps4LoaderDirectory = ".", PcImage = "", Donors = donors,
        });
        void Set(string field, object value) => typeof(T7ZonePort.Job).GetField(field, BindingFlags.NonPublic | BindingFlags.Instance)!.SetValue(job, value);
        Set("_context", context);
        Set("_streamed", true);
        Set("_converters", converters);
        Set("_outputIndex", indexes);
        job.Assets();
        return job;
    }

    public static void Run()
    {
        foreach (bool existing in new[] { false, true })
        {
            var job = Assemble(existing, false, out var builder);
            int technique = builder.Assets.FindIndex(a => a.Type == T7AssetTypes.TechniqueSet && a.Name == Name && a.Main.Count > 0);
            Program.Check(!job.Ended && technique >= 0 && builder.Assets.Count == 3
                && builder.Assets.Count(a => a.Type == T7AssetTypes.TechniqueSet) == 1,
                existing ? "existing equivalent technique avoids a duplicate" : "alias-only technique materialized exactly once, unused technique omitted");
            if (job.Ended || technique < 0)
                continue;
            byte[] bytes = builder.Layout();
            var list = T7ZoneList.Parse(bytes);
            // Model the verified loader's header-cell mapping for the synthetic
            // top-level outputs. The production linker must resolve both aliases.
            var layout = new T7Walk { Platform = "ps4", ZoneBytes = bytes.Length };
            layout.Preamble.Add(new T7Walk.Span(T7WalkKind.Read, list.AssetTableOffset, 16L * list.Assets.Count, new T7BlockAddress(1, 0)));
            for (int i = 0; i < builder.Assets.Count; i++)
            {
                var a = builder.Assets[i];
                var entry = new T7Walk.Asset { Index = i, Type = a.Type };
                entry.Registrations.Add(new T7Walk.Registration(a.Type, a.Name ?? "", T7BlockAddress.None, 0));
                layout.Assets.Add(entry);
            }
            var indexed = new T7WalkIndex("synthetic_layout", bytes, layout);
            var problems = builder.Link(bytes, indexed);
            ulong expected = new T7BlockAddress(1, 16L * technique + 8).Packed;
            Program.Check(problems.Count == 0 && builder.Fixups.Count == 2
                && builder.Fixups.All(f => BinaryPrimitives.ReadUInt64LittleEndian(bytes.AsSpan((int)f.Field)) == expected),
                "both external alias fixups resolve to the emitted technique header");
        }
        var failed = Assemble(false, true, out var failedBuilder);
        Program.Check(failed.Ended && failed.Result?.Success == false && failedBuilder.Assets.Count == 0,
            "unconvertible alias target stops assembly before output");
    }
}
