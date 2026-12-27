import AppKit

public final class ClipboardGuard {
    private let pb: NSPasteboard
    private var saved: [[(NSPasteboard.PasteboardType, Data)]] = []
    private var ourChangeCount = -1

    public init(pasteboard: NSPasteboard = .general) { pb = pasteboard }

    public func snapshot() {
        saved = (pb.pasteboardItems ?? []).map { item in
            item.types.compactMap { t in item.data(forType: t).map { (t, $0) } }
        }
    }

    public func setTemporary(_ text: String) {
        pb.clearContents()

        let item = NSPasteboardItem()
        item.setString(text, forType: .string)
        for t in PasteboardChange.transientTypes where t != "org.nspasteboard.ConcealedType" {
            item.setData(Data(), forType: NSPasteboard.PasteboardType(t))
        }
        pb.writeObjects([item])
        ourChangeCount = pb.changeCount
    }

    @discardableResult
    public func restore() -> Bool {
        guard pb.changeCount == ourChangeCount else { return false }
        pb.clearContents()
        let items: [NSPasteboardItem] = saved.map { entries in
            let it = NSPasteboardItem()
            for (t, d) in entries { it.setData(d, forType: t) }
            return it
        }
        if !items.isEmpty { pb.writeObjects(items) }
        return true
    }
}
