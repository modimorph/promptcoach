import AppKit
import CoachCore

enum AXSelectionTest {
    static let text = "Hello team. Can we also have the tool redo wording [Image #24] the text I chose? Thanks."

    static func runTarget() -> Never {
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)
        let w = NSWindow(contentRect: NSRect(x: -4000, y: -4000, width: 600, height: 300), styleMask: [.titled], backing: .buffered, defer: false)
        let edit = NSTextView(frame: NSRect(x: 0, y: 150, width: 600, height: 150)); edit.string = text; edit.isEditable = true
        let ro = NSTextView(frame: NSRect(x: 0, y: 0, width: 600, height: 150)); ro.string = "read only page text, select me if you can"; ro.isEditable = false
        w.contentView?.addSubview(edit); w.contentView?.addSubview(ro)
        w.orderFrontRegardless()
        DispatchQueue.main.asyncAfter(deadline: .now() + 30) { exit(0) }
        app.run()
        exit(0)
    }

    final class Upper: Rewriter, @unchecked Sendable {
        func rewrite(_ text: String, onPartial: (@Sendable (String) -> Void)?) async throws -> RewriteResult {
            RewriteResult(text: text.uppercased(), latencyMs: 0, modelVersion: "test")
        }
    }

    final class Env: WriteEnvironment {
        let f: TextFieldAccess; var keys = 0
        init(_ f: TextFieldAccess) { self.f = f }
        func focusedField() -> TextFieldAccess? { f }
        func sendSelectAll() { keys += 1 }
        func sendShiftLeft(_ count: Int) { keys += 1 }
        func sendPaste() { keys += 1 }
        func setClipboard(_ text: String) {}
        func restoreClipboard() {}
        func pause(ms: Int) async { try? await Task.sleep(nanoseconds: UInt64(ms) * 1_000_000) }
    }

    static func textViews(_ app: AXUIElement) -> [AXUIElement] {
        var out: [AXUIElement] = []
        func walk(_ e: AXUIElement, _ d: Int) {
            if (AX.attr(e, kAXRoleAttribute as String) as? String) == "AXTextArea" { out.append(e) }
            guard d < 8, let kids = AX.attr(e, kAXChildrenAttribute as String) as? [AXUIElement] else { return }
            kids.forEach { walk($0, d + 1) }
        }
        (AX.attr(app, kAXWindowsAttribute as String) as? [AXUIElement] ?? []).forEach { walk($0, 0) }
        return out
    }

    static func run(out: String?) -> Never {
        var lines: [String] = []
        var ok = true
        func check(_ name: String, _ cond: Bool, _ detail: String = "") { lines.append("\(cond ? "PASS" : "FAIL") \(name)\(detail.isEmpty ? "" : ": " + detail)"); ok = ok && cond }
        lines.append("trusted=\(AXIsProcessTrusted())")
        let p = Process()
        p.executableURL = URL(fileURLWithPath: CommandLine.arguments[0]); p.arguments = ["--ax-target"]
        try? p.run()
        helper = p
        let appEl = AXUIElementCreateApplication(p.processIdentifier)
        var views: [AXUIElement] = []
        for _ in 0..<40 { views = textViews(appEl); if views.count >= 2 { break }; Thread.sleep(forTimeInterval: 0.1) }
        guard views.count >= 2 else {
            check("helper text views found via AX", false, "found \(views.count)")
            finish(lines, ok: false, out: out)
        }
        let editEl = views.first { (AX.attr($0, kAXValueAttribute as String) as? String) == text }
        let roEl = views.first { (AX.attr($0, kAXValueAttribute as String) as? String) != text }
        guard let editEl, let roEl else { check("editable and read-only views", false); finish(lines, ok: false, out: out) }
        let field = AXTextField(element: editEl, bundleID: "test.target")

        let selText = "we also have the tool redo wording [Image #24] the text I chose"
        let r = (text as NSString).range(of: selText)
        check("set selection range", field.setSelectedRange(r))
        let info = AX.info(editEl, pid: p.processIdentifier, bundle: "test.target")
        check("AX.info reads the selection", info?.selection.map { $0.location == r.location && $0.length == r.length } ?? false)
        check("selection is editable", info?.selectionEditable == true)
        let snap = FieldSnapshot(fieldID: 1, bundleID: "test.target", role: info?.role ?? "", text: text,
                                 range: NSRange(location: 0, length: (text as NSString).length), source: "typed", capturable: true)
        let sem = DispatchSemaphore(value: 0)
        var result = ""
        Task.detached {
            defer { sem.signal() }
            guard let req = SelectionRequest.ax(field: snap, value: info?.value ?? "", range: r, prov: Provenance(locked: text), trigger: "selection"),
                  let o = try? await SpanRewriter(base: Upper()).rewrite(req.snapshot.spans, outer: req.context, unlockOther: true, onPartial: nil) else { return }
            let env = Env(field)
            let w = await ReplaceEngine(config: CaptureConfig()).replace(req.snapshot, with: o.result.text, in: field, env: env)
            result = "\(w) keys=\(env.keys) rewrite=\(o.result.text) intact=\(o.plan.lockedIntact(in: o.result.text))"
        }
        sem.wait()
        let after = field.readValue() ?? ""
        let want = "Hello team. Can WE ALSO HAVE THE TOOL REDO WORDING [Image #24] THE TEXT I CHOSE? Thanks."
        check("replace wrote only the selection via kAXSelectedText", result.hasPrefix("written(CoachCore.WriteMethod.axSelectedText)") && after == want,
              result.replacingOccurrences(of: selText.uppercased(), with: "<rewrite>"))
        check("[Image #24] byte-identical", after.contains("[Image #24]") && !after.contains("[IMAGE"))

        _ = field.setValue("please check the [draft notes and fix them now")
        let r2 = NSRange(location: 7, length: ("please check the [draft notes and fix them now" as NSString).length - 7)
        _ = field.setSelectedRange(r2)
        let v2 = field.readValue() ?? ""
        let snap2 = FieldSnapshot(fieldID: 1, bundleID: "test.target", role: "AXTextArea", text: v2, range: NSRange(location: 0, length: (v2 as NSString).length), source: "typed", capturable: true)
        var res2 = ""
        Task.detached {
            defer { sem.signal() }
            guard let req = SelectionRequest.ax(field: snap2, value: v2, range: r2, prov: Provenance(locked: v2), trigger: "selection"),
                  let o = try? await SpanRewriter(base: Upper()).rewrite(req.snapshot.spans, outer: req.context, unlockOther: true, onPartial: nil) else { return }
            _ = await ReplaceEngine(config: CaptureConfig()).replace(req.snapshot, with: o.result.text, in: field, env: Env(field))
            res2 = o.result.text
        }
        sem.wait()
        check("unbalanced [draft stays as typed", (field.readValue() ?? "") == "please CHECK THE [draft NOTES AND FIX THEM NOW", "\(field.readValue() ?? "nil") / \(res2)")

        let ro = AXTextField(element: roEl, bundleID: "test.target")
        _ = ro.setSelectedRange(NSRange(location: 0, length: 9))
        let roInfo = AX.info(roEl, pid: p.processIdentifier, bundle: "test.target")
        check("read-only selection is seen but not editable", (roInfo?.selection?.length ?? 0) == 9 && roInfo?.selectionEditable == false,
              "len=\(roInfo?.selection?.length ?? -1) editable=\(roInfo?.selectionEditable ?? true)")
        finish(lines, ok: ok, out: out)
    }

    static var helper: Process?

    static func finish(_ lines: [String], ok: Bool, out: String?) -> Never {
        helper?.terminate()
        let text = (lines + [ok ? "AX SELECTION PASS" : "AX SELECTION FAIL"]).joined(separator: "\n")
        print(text)
        if let out { try? (text + "\n").write(toFile: out, atomically: true, encoding: .utf8) }
        exit(ok ? 0 : 1)
    }
}
