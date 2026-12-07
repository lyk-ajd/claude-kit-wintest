import SwiftUI
import AppKit

/// 엔티티 페이지 · 리포트 · Claude 답을 그리는 작은 마크다운 보기.
/// [[records/…|제목]] 과 Claude 답의 `records/…md` `mm:ss` 는 눌러서 그 기록(그 시각)으로 가는 링크가 된다.
enum MDBlock {
    case h1(String), h2(String), h3(String), h4(String)
    case bullet(String, Int, String)      // 글, 들여쓰기, 표시(• 또는 1.)
    case check(Bool, String, Int)
    case quote(String)
    case para(String)
    case table([[String]])
    case code(String)
    case rule
    case gap
}

enum MD {
    static func blocks(_ text: String) -> [MDBlock] {
        var lines = text.components(separatedBy: "\n")
        if lines.first == "---", let end = lines.dropFirst().firstIndex(of: "---") { lines.removeSubrange(0...end) }
        var out: [MDBlock] = []
        var i = 0
        while i < lines.count {
            let raw = lines[i]
            let l = raw.trimmingCharacters(in: .whitespaces)
            let indent = (raw.prefix { $0 == " " }.count) / 2
            if l.hasPrefix("```") {
                var code: [String] = []; i += 1
                while i < lines.count, !lines[i].trimmingCharacters(in: .whitespaces).hasPrefix("```") { code.append(lines[i]); i += 1 }
                out.append(.code(code.joined(separator: "\n"))); i += 1; continue
            }
            if l.hasPrefix("|") {
                var rows: [[String]] = []
                while i < lines.count, lines[i].trimmingCharacters(in: .whitespaces).hasPrefix("|") {
                    let r = lines[i].trimmingCharacters(in: .whitespaces)
                    if r.range(of: #"^\|[\s:\-|]+\|$"#, options: .regularExpression) == nil {
                        rows.append(r.split(separator: "|", omittingEmptySubsequences: false).dropFirst().dropLast()
                            .map { $0.trimmingCharacters(in: .whitespaces) })
                    }
                    i += 1
                }
                out.append(.table(rows)); continue
            }
            if l.isEmpty { if case .gap? = out.last {} else if !out.isEmpty { out.append(.gap) } }
            else if l.hasPrefix("#### ") { out.append(.h4(String(l.dropFirst(5)))) }
            else if l.hasPrefix("### ") { out.append(.h3(String(l.dropFirst(4)))) }
            else if l.hasPrefix("## ") { out.append(.h2(String(l.dropFirst(3)))) }
            else if l.hasPrefix("# ") { out.append(.h1(String(l.dropFirst(2)))) }
            else if l == "---" || l == "***" { out.append(.rule) }
            else if l.hasPrefix("- [ ] ") || l.hasPrefix("- [x] ") || l.hasPrefix("- [X] ") {
                out.append(.check(!l.hasPrefix("- [ ]"), String(l.dropFirst(6)), indent))
            }
            else if l.hasPrefix("- ") || l.hasPrefix("* ") { out.append(.bullet(String(l.dropFirst(2)), indent, "•")) }
            else if let r = l.range(of: #"^\d+[.)] "#, options: .regularExpression) {
                out.append(.bullet(String(l[r.upperBound...]), indent, String(l[r].dropLast())))
            }
            else if l.hasPrefix("> ") || l == ">" { out.append(.quote(String(l.dropFirst(2)))) }
            else { out.append(.para(l)) }
            i += 1
        }
        return out
    }

    static func enc(_ s: String) -> String { s.addingPercentEncoding(withAllowedCharacters: .alphanumerics) ?? s }

    static let wiki = try! NSRegularExpression(pattern: #"\[\[([^\]\|]+)(?:\|([^\]]+))?\]\]"#)
    // `records/2026/11/<id>.md` `12:34`  ·  records/…md 12:34  ·  `records/…md:12:34`
    static let bare = try! NSRegularExpression(pattern:
        #"`?(records/\d{4}/\d{2}/[^\s`\)\]\|,]+?)(?:\.md)?`?((?:(?::|\s*[·,]?\s*)`?\d{1,2}:\d{2}(?::\d{2})?`?)*)(?=[\s,.)\]·]|$)"#)
    static let times = try! NSRegularExpression(pattern: #"\d{1,2}:\d{2}(?::\d{2})?"#)

    static let clock = try! NSRegularExpression(pattern: #"(?<![\d:/\w])(\d{1,2}:\d{2}(?::\d{2})?)(?![\d:])"#)

    static func linkify(_ s: String, title: (String) -> String?, record: String? = nil) -> String {
        var t = Fmt.nodash(s.replacingOccurrences(of: #"<!--.*?-->"#, with: "", options: .regularExpression))
        if let rec = record {        // 회의록 안의 시각 → 그 기록의 그 시각부터 재생
            let ms = clock.matches(in: t, range: NSRange(t.startIndex..., in: t))
            for m in ms.reversed() {
                guard let r = Range(m.range(at: 1), in: t) else { continue }
                let x = String(t[r])
                t.replaceSubrange(r, with: "[\(x)](va://open?p=\(enc(rec))&t=\(enc(x)))")
            }
            return t
        }
        func clean(_ x: String) -> String { x.replacingOccurrences(of: "[", with: "(").replacingOccurrences(of: "]", with: ")") }
        func replace(_ re: NSRegularExpression, _ make: (NSTextCheckingResult, String) -> String) {
            let ms = re.matches(in: t, range: NSRange(t.startIndex..., in: t))
            for m in ms.reversed() {
                guard let r = Range(m.range, in: t) else { continue }
                t.replaceSubrange(r, with: make(m, t))
            }
        }
        func g(_ m: NSTextCheckingResult, _ i: Int, _ s: String) -> String? {
            guard m.range(at: i).location != NSNotFound, let r = Range(m.range(at: i), in: s) else { return nil }
            return String(s[r])
        }
        replace(wiki) { m, s in
            let p = g(m, 1, s) ?? ""
            var label = g(m, 2, s) ?? (title(p) ?? (p as NSString).lastPathComponent)
            if label == "근거" { label = "근거" }
            // 기록만 링크. 사람 · 프로젝트 같은 이름 페이지는 앱 메뉴를 없애서(11-06) 글자로만
            let isRecord = p.hasPrefix("records/") || p.range(of: #"^\d{4}-\d\d-\d\d-\d{4}"#, options: .regularExpression) != nil
            return isRecord || p.hasPrefix("flows/") ? "[\(clean(label))](va://open?p=\(enc(p)))" : clean(label)   // 흐름(11-08)도 링크
        }
        replace(bare) { m, s in      // 시각이 여러 개면 첫 시각은 제목과 함께, 나머지는 시각만 링크
            let p = g(m, 1, s) ?? ""
            let tail = g(m, 2, s) ?? ""
            let ts = times.matches(in: tail, range: NSRange(tail.startIndex..., in: tail)).compactMap { Range($0.range, in: tail).map { String(tail[$0]) } }
            let name = title(p) ?? (p as NSString).lastPathComponent
            guard let t0 = ts.first else { return "[📄 \(clean(name))](va://open?p=\(enc(p)))" }
            return (["[📄 \(clean(name)) · \(t0)](va://open?p=\(enc(p))&t=\(enc(t0)))"]
                    + ts.dropFirst().map { "[\($0)](va://open?p=\(enc(p))&t=\(enc($0)))" }).joined(separator: ", ")
        }
        return t
    }

    static func inline(_ s: String, title: (String) -> String?, record: String? = nil) -> AttributedString {
        let md = linkify(s, title: title, record: record)
        if let a = try? AttributedString(markdown: md, options: .init(interpretedSyntax: .inlineOnlyPreservingWhitespace)) { return a }
        return AttributedString(md)
    }
}

/// 마크다운 한 장을 NSAttributedString 한 덩어리로 만들어 NSTextView 하나에 그린다(11-08).
/// SwiftUI Text 를 블록마다 따로 그리면 선택이 블록 하나 안에서만 돼서, 여러 문단 · 목록 · 표를 걸쳐 끌어 고르고 ⌘A · ⌘C 가 되게 바꿨다.
/// 글자색은 시스템 색(labelColor 등)이라 다크 · 라이트를 따라간다. 링크(va://)는 openURL 로 넘겨 RootView 가 연다.
struct MDView: View {
    @EnvironmentObject var store: Store
    @Environment(\.openURL) private var openURL
    let text: String
    var compact = false
    var record: String? = nil     // 회의록이면 그 기록 경로(안의 시각을 링크로)
    var color: NSColor? = nil     // 글자색(실패한 답은 빨강). 없으면 시스템 글자색

    var body: some View {
        SelectableText(attr: MDRender.cached(text, compact: compact, record: record, color: color, version: store.records.count,
                                             title: { store.title(for: $0) }),
                       onLink: { openURL($0) })
            .frame(maxWidth: .infinity, alignment: .leading)
    }
}

/// 마크다운 블록 → NSAttributedString. 화면 모양은 예전 SwiftUI 보기(글꼴 · 간격 · 표 · 코드 · 인용)를 그대로 옮겼다.
enum MDRender {
    private static var cache: [String: NSAttributedString] = [:]

    /// 물어보기 화면은 1초마다 다시 그려진다 → 같은 글은 한 번만 만든다(그래야 선택도 안 풀린다)
    static func cached(_ text: String, compact: Bool, record: String?, color: NSColor?, version: Int,
                       title: (String) -> String?) -> NSAttributedString {
        let key = "\(compact)|\(record ?? "")|\(color.map { "\($0)" } ?? "")|\(version)|\(text)"
        if let a = cache[key] { return a }
        if cache.count > 300 { cache.removeAll() }
        let a = render(text, compact: compact, record: record, color: color, title: title)
        cache[key] = a
        return a
    }

    static func dyn(_ light: NSColor, _ dark: NSColor) -> NSColor {
        NSColor(name: nil) { $0.bestMatch(from: [.aqua, .darkAqua]) == .darkAqua ? dark : light }
    }
    static let soft = dyn(NSColor(white: 0, alpha: 0.05), NSColor(white: 1, alpha: 0.07))     // 표 · 코드 바탕
    static let head = dyn(NSColor(white: 0, alpha: 0.09), NSColor(white: 1, alpha: 0.11))     // 표 머리 칸
    static let line = dyn(NSColor(white: 0, alpha: 0.12), NSColor(white: 1, alpha: 0.16))     // 표 칸 선 · 인용 막대

    static func font(_ style: NSFont.TextStyle, bold: Bool = false) -> NSFont {
        let f = NSFont.preferredFont(forTextStyle: style)
        return bold ? NSFontManager.shared.convert(f, toHaveTrait: .boldFontMask) : f
    }

    static func render(_ text: String, compact: Bool, record: String?, color: NSColor?, title: (String) -> String?) -> NSAttributedString {
        let ink = color ?? .labelColor, sub = NSColor.secondaryLabelColor
        let body = font(.body), sp: CGFloat = compact ? 3 : 5
        let out = NSMutableAttributedString()
        var first = true

        func style(_ before: CGFloat, head: CGFloat = 0, first lead: CGFloat? = nil, tab: CGFloat? = nil,
                   blocks: [NSTextBlock] = []) -> NSMutableParagraphStyle {
            let p = NSMutableParagraphStyle()
            // 상자(NSTextBlock) 문단에 문단 간격을 주면 AppKit 이 상자를 통째로 무시한다(인용 막대 · 코드 바탕이 사라짐) → 상자 바깥 여백으로
            if blocks.isEmpty { p.paragraphSpacingBefore = before }
            else if before > 0 { blocks.forEach { $0.setWidth(before, type: .absoluteValueType, for: .margin, edge: .minY) } }
            p.headIndent = head; p.firstLineHeadIndent = lead ?? head
            if let t = tab { p.tabStops = [NSTextTab(textAlignment: .left, location: t)]; p.defaultTabInterval = t }
            p.textBlocks = blocks
            return p
        }
        func inl(_ s: String, _ f: NSFont, _ c: NSColor, _ p: NSParagraphStyle, strike: Bool = false, italic: Bool = false) -> NSAttributedString {
            ns(MD.inline(s, title: title, record: record), font: f, color: c, para: p, strike: strike, italic: italic)
        }
        func put(_ a: NSAttributedString, _ p: NSParagraphStyle) {
            out.append(a)
            out.append(NSAttributedString(string: "\n", attributes: [.font: a.length > 0 ? (a.attribute(.font, at: a.length - 1, effectiveRange: nil) ?? body) : body,
                                                                    .paragraphStyle: p]))
        }
        /// 인용 · 코드 · 가로줄 상자. 폭(100%)을 꼭 준다: 안 주면 한글처럼 대체 글꼴로 그리는 글자로 시작하는 문단에서 AppKit 이 상자를 무시한다
        func box() -> NSTextBlock {
            let b = NSTextBlock()
            b.setValue(100, type: .percentageValueType, for: .width)
            return b
        }
        /// 블록 사이 간격(예전 VStack spacing) + 블록 위 여백(예전 padding top)
        func gap(_ top: CGFloat = 0) -> CGFloat { defer { first = false }; return (first ? 0 : sp) + top }

        for b in MD.blocks(text) {
            switch b {
            case .h1(let s): let p = style(gap()); p.paragraphSpacing = 4; put(inl(s, font(.title2, bold: true), ink, p), p)
            case .h2(let s): let p = style(gap(10)); put(inl(s, font(.headline), ink, p), p)
            case .h3(let s): let p = style(gap(8)); put(inl(s, font(.headline), ink, p), p)
            case .h4(let s): let p = style(gap(4)); put(inl(s, font(.subheadline, bold: true), ink, p), p)
            case .bullet(let s, let n, let mark):
                let left = CGFloat(n) * 16, w = max(10, (mark as NSString).size(withAttributes: [.font: body]).width) + 6
                let p = style(gap(), head: left + w, first: left, tab: left + w)
                let a = NSMutableAttributedString(string: mark + "\t", attributes: [.font: body, .foregroundColor: sub, .paragraphStyle: p])
                a.append(inl(s, body, ink, p))
                put(a, p)
            case .check(let done, let s, let n):
                let left = CGFloat(n) * 16, w: CGFloat = 20
                let p = style(gap(), head: left + w, first: left, tab: left + w)
                let a = NSMutableAttributedString(string: (done ? "\u{2611}" : "\u{2610}") + "\t",
                                                  attributes: [.font: body, .foregroundColor: done ? NSColor.systemGreen : sub, .paragraphStyle: p])
                a.append(inl(s, body, done ? sub : ink, p, strike: done))
                put(a, p)
            case .quote(let s):
                let blk = box()
                blk.setWidth(3, type: .absoluteValueType, for: .border, edge: .minX)
                blk.setBorderColor(line, for: .minX)
                blk.setWidth(5, type: .absoluteValueType, for: .padding, edge: .minX)
                let p = style(gap(), blocks: [blk])
                put(inl(s, body, sub, p, italic: true), p)
            case .para(let s): let p = style(gap()); put(inl(s, body, ink, p), p)
            case .table(let rows):
                let cols = rows.map(\.count).max() ?? 0
                guard cols > 0 else { continue }
                let t = NSTextTable()
                t.numberOfColumns = cols; t.collapsesBorders = true; t.layoutAlgorithm = .automaticLayoutAlgorithm
                let top = gap()
                if top > 0 { t.setWidth(top, type: .absoluteValueType, for: .margin, edge: .minY) }
                for (i, r) in rows.enumerated() {
                    for j in 0..<cols {
                        let c = NSTextTableBlock(table: t, startingRow: i, rowSpan: 1, startingColumn: j, columnSpan: 1)
                        c.setWidth(4, type: .absoluteValueType, for: .padding)
                        c.setWidth(7, type: .absoluteValueType, for: .padding, edge: .minX)
                        c.setWidth(7, type: .absoluteValueType, for: .padding, edge: .maxX)
                        c.setWidth(0.5, type: .absoluteValueType, for: .border)
                        c.setBorderColor(line)
                        c.backgroundColor = i == 0 ? head : soft      // 바탕은 칸마다(표 바탕을 주면 위 여백까지 칠해진다)
                        let p = style(0, blocks: [c])
                        let cell = j < r.count ? r[j] : ""
                        put(inl(cell, i == 0 ? font(.caption1, bold: true) : font(.callout), i == 0 ? sub : ink, p), p)
                    }
                }
            case .code(let s):
                let blk = box()
                blk.setWidth(8, type: .absoluteValueType, for: .padding)
                blk.backgroundColor = soft
                let mono = NSFont.monospacedSystemFont(ofSize: font(.callout).pointSize, weight: .regular)
                let top = gap()
                for (i, l) in s.components(separatedBy: "\n").enumerated() {
                    let p = style(i == 0 ? top : 0, blocks: [blk])
                    put(NSAttributedString(string: Fmt.nodash(l), attributes: [.font: mono, .foregroundColor: ink, .paragraphStyle: p]), p)
                }
            case .rule:
                let blk = box()
                blk.setWidth(1, type: .absoluteValueType, for: .border, edge: .maxY)
                blk.setBorderColor(NSColor.separatorColor, for: .maxY)
                blk.setWidth(4, type: .absoluteValueType, for: .margin, edge: .maxY)
                let p = style(gap(4), blocks: [blk])
                p.minimumLineHeight = 1; p.maximumLineHeight = 1
                put(NSAttributedString(string: " ", attributes: [.font: NSFont.systemFont(ofSize: 1), .paragraphStyle: p]), p)
            case .gap:
                let h: CGFloat = compact ? 2 : 4
                let p = style(gap()); p.minimumLineHeight = h; p.maximumLineHeight = h
                put(NSAttributedString(string: "", attributes: [.font: NSFont.systemFont(ofSize: 1), .paragraphStyle: p]), p)
            }
        }
        if out.length > 0 { out.deleteCharacters(in: NSRange(location: out.length - 1, length: 1)) }   // 마지막 줄바꿈
        return out
    }

    /// SwiftUI 용 AttributedString(굵게 · 기울임 · 코드 · 링크 표시) → AppKit 글꼴 · 속성
    static func ns(_ a: AttributedString, font f0: NSFont, color: NSColor, para: NSParagraphStyle, strike: Bool, italic: Bool) -> NSAttributedString {
        let out = NSMutableAttributedString()
        let fm = NSFontManager.shared
        for run in a.runs {
            var f = italic ? fm.convert(f0, toHaveTrait: .italicFontMask) : f0
            var at: [NSAttributedString.Key: Any] = [.foregroundColor: color, .paragraphStyle: para]
            if strike { at[.strikethroughStyle] = NSUnderlineStyle.single.rawValue }
            if let i = run.inlinePresentationIntent {
                if i.contains(.stronglyEmphasized) { f = fm.convert(f, toHaveTrait: .boldFontMask) }
                if i.contains(.emphasized) { f = fm.convert(f, toHaveTrait: .italicFontMask) }
                if i.contains(.code) { f = .monospacedSystemFont(ofSize: f.pointSize * 0.95, weight: .regular); at[.backgroundColor] = soft }
                if i.contains(.strikethrough) { at[.strikethroughStyle] = NSUnderlineStyle.single.rawValue }
            }
            if let u = run.link { at[.link] = u }
            at[.font] = f
            out.append(NSAttributedString(string: String(a[run.range].characters), attributes: at))
        }
        return out
    }

    /// 복사 · 끌어 놓기용: 화면 색(다크 화면이면 흰 글자) · 앱 안 링크를 빼서 다른 앱에 붙여도 글자가 보이게
    static func forCopy(_ a: NSAttributedString) -> NSAttributedString {
        let m = NSMutableAttributedString(attributedString: a)
        let all = NSRange(location: 0, length: m.length)
        for k in [NSAttributedString.Key.foregroundColor, .backgroundColor, .link, .strikethroughColor] { m.removeAttribute(k, range: all) }
        return m
    }

    static func copy(_ a: NSAttributedString) {
        NSPasteboard.general.clearContents()
        NSPasteboard.general.writeObjects([forCopy(a)])
    }
}

/// 고를 수만 있는(고칠 수 없는) 글 상자. 높이는 받은 폭에 맞춰 잰다.
final class MDTextView: NSTextView {
    /// 줄바꿈 폭은 늘 실제 폭으로. SwiftUI 가 여러 폭으로 재 보고 나서 같은 폭으로 놓으면 widthTracksTextView 가 안 움직여 잰 폭이 남는다
    func syncWidth() {
        guard let tc = textContainer, bounds.width > 0, abs(tc.containerSize.width - bounds.width) > 0.5 else { return }
        tc.containerSize = NSSize(width: bounds.width, height: .greatestFiniteMagnitude)
    }
    override func setFrameSize(_ s: NSSize) { super.setFrameSize(s); syncWidth() }
    override func viewWillDraw() { syncWidth(); super.viewWillDraw() }

    override func writeSelection(to pboard: NSPasteboard, types: [NSPasteboard.PasteboardType]) -> Bool {
        let r = selectedRange()
        guard r.length > 0, let ts = textStorage else { return false }
        pboard.clearContents()
        return pboard.writeObjects([MDRender.forCopy(ts.attributedSubstring(from: r))])
    }
}

struct SelectableText: NSViewRepresentable {
    let attr: NSAttributedString
    var onLink: (URL) -> Void = { _ in }

    final class Coordinator: NSObject, NSTextViewDelegate {
        var onLink: (URL) -> Void = { _ in }
        var shown: NSAttributedString?
        func textView(_ textView: NSTextView, clickedOnLink link: Any, at charIndex: Int) -> Bool {
            guard let u = (link as? URL) ?? (link as? String).flatMap(URL.init(string:)) else { return false }
            onLink(u); return true
        }
    }

    func makeCoordinator() -> Coordinator { Coordinator() }

    func makeNSView(context: Context) -> MDTextView {
        let tv = MDTextView(usingTextLayoutManager: false)      // 표(NSTextTable)를 그리려면 TextKit 1
        tv.isEditable = false; tv.isSelectable = true; tv.isRichText = true
        tv.drawsBackground = false; tv.focusRingType = .none
        tv.textContainerInset = .zero
        tv.textContainer?.lineFragmentPadding = 0
        tv.textContainer?.widthTracksTextView = true
        tv.isVerticallyResizable = false; tv.isHorizontallyResizable = false
        tv.linkTextAttributes = [.foregroundColor: NSColor.controlAccentColor, .cursor: NSCursor.pointingHand]
        tv.delegate = context.coordinator
        tv.setContentHuggingPriority(.defaultLow, for: .horizontal)
        tv.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
        return tv
    }

    func updateNSView(_ tv: MDTextView, context: Context) {
        context.coordinator.onLink = onLink
        if context.coordinator.shown !== attr {             // 글이 그대로면 건드리지 않는다(고른 범위가 안 풀리게)
            tv.textStorage?.setAttributedString(attr)
            context.coordinator.shown = attr
        }
    }

    func sizeThatFits(_ proposal: ProposedViewSize, nsView tv: MDTextView, context: Context) -> CGSize? {
        guard let lm = tv.layoutManager, let tc = tv.textContainer else { return nil }
        // 폭을 안 주거나(이상적 크기) 무한이면 지금 폭(없으면 600)으로 잰다. 너무 좁게 재 보는 경우는 40 으로
        let given = proposal.width.flatMap { $0.isFinite ? $0 : nil }
        let w = max(40, given ?? (tv.bounds.width > 0 ? tv.bounds.width : 600))
        if abs(tc.containerSize.width - w) > 0.5 { tc.containerSize = NSSize(width: w, height: .greatestFiniteMagnitude) }
        lm.ensureLayout(for: tc)
        return CGSize(width: w, height: ceil(lm.usedRect(for: tc).height))
    }
}
