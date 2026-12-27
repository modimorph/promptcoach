import Foundation

public enum BoxEvent: CaseIterable, Equatable {

    case deny, approveDone, submitInTarget

    case timeout, plainEsc, focusLost, appChanged, fieldLostFocus, submit, typing, pasteLanded,
         serverError, lockedChanged, noChange, sleepWake, screenChange, retrigger, reload,
         menuPause, menuOff, menuExclude, pauseFile, approveFailed
}

public enum BoxIssue: Equatable {
    case fieldChanged, targetNotFocused, serverOffline, paused, excluded, noChange, replaceFailed, tooShort, tooLong

    case caretMoved

    case unsafeRead

    case badOutput

    public var text: String {
        switch self {
        case .fieldChanged: return "field changed \u{2014} rewriting soon"
        case .caretMoved: return "caret moved \u{2014} keep typing or \u{2318}R"
        case .badOutput: return "bad model output \u{2014} \u{2318}R"
        case .unsafeRead: return "couldn't read the input safely \u{2014} nothing will be written"
        case .targetNotFocused: return "target not focused \u{2014} click the field, then Approve"
        case .serverOffline: return "server offline \u{2014} retry \u{2318}R"
        case .paused: return "Prompt Coach is off or paused \u{2014} Deny to dismiss"
        case .excluded: return "this app is excluded \u{2014} Deny to dismiss"
        case .tooShort: return "text too short to rewrite \u{2014} type more, then \u{2318}R"
        case .tooLong: return "text too long to rewrite \u{2014} Deny to dismiss"
        case .noChange: return "no change suggested \u{2014} Deny to dismiss"
        case .replaceFailed: return "could not replace in this app \u{2014} copy the text by hand"
        }
    }
}

public enum BoxOutcome: Equatable {
    case close
    case stay(BoxIssue?)
}

public enum BoxPolicy {

    public static func notCapturableIssue(_ snap: FieldSnapshot?) -> BoxIssue {
        guard let s = snap else { return .targetNotFocused }
        if s.unsafeRead { return .unsafeRead }
        return s.keystroke && s.text.isEmpty ? .caretMoved : .fieldChanged
    }

    public static func restoresApprove(issue: BoxIssue?, readyOriginal: String?, text: String, capturable: Bool) -> Bool {
        guard capturable, let o = readyOriginal, !o.isEmpty, text == o else { return false }
        switch issue {
        case .caretMoved?, .fieldChanged?, .targetNotFocused?: return true
        default: return false
        }
    }

    public static func isOwnBoxKey(keyCode: Int, command: Bool, option: Bool, control: Bool) -> Bool {
        if control && option && keyCode == 15 { return true }
        if command && [36, 76, 15].contains(keyCode) { return true }
        if command && option && [14, 123, 124].contains(keyCode) { return true }
        if keyCode == escKeyCode && option { return true }
        return false
    }

    public static let escKeyCode = 53
    public static let returnKeyCode = 36
    public static let denyModifiers = 2048
    public static let approveModifiers = 256
    public static let footer = "Deny \u{2325}Esc  \u{00B7}  Reload \u{2318}R / \u{2303}\u{2325}R  \u{00B7}  Approve \u{2318}\u{21A9}  \u{00B7}  Rewrite \u{2325}\u{2318}R  \u{00B7}  Versions \u{2325}\u{2318}\u{2190}\u{2192}  \u{00B7}  Collapse \u{2325}\u{2318}E"

    public static func outcome(_ e: BoxEvent) -> BoxOutcome {
        switch e {
        case .deny, .approveDone, .submitInTarget: return .close
        case .fieldLostFocus, .focusLost, .appChanged: return .stay(.targetNotFocused)
        case .submit, .typing, .pasteLanded, .lockedChanged: return .stay(.fieldChanged)
        case .serverError: return .stay(.serverOffline)
        case .noChange: return .stay(.noChange)
        case .menuPause, .menuOff, .pauseFile: return .stay(.paused)
        case .menuExclude: return .stay(.excluded)
        case .approveFailed: return .stay(.replaceFailed)
        case .timeout, .plainEsc, .sleepWake, .screenChange, .retrigger, .reload: return .stay(nil)
        }
    }

    public static func autoSelectionStarts(approving: Bool, boxVisible: Bool, sameSelectionShown: Bool) -> Bool {
        if approving { return false }
        if boxVisible && sameSelectionShown { return false }
        return true
    }

    public static func waitsForWholeRead(keystroke: Bool, whole: Bool, capturable: Bool, wholeReadPending: Bool) -> Bool {
        keystroke && !whole && capturable && wholeReadPending
    }

    public static func writeFailure(_ why: WriteFailure) -> (text: String, retry: Bool) {
        switch why {
        case .focusMoved: return (BoxIssue.targetNotFocused.text, true)
        case .textChanged, .notCapturable: return (BoxIssue.fieldChanged.text, false)
        case .verifyFailed, .noMethod, .unreadable: return (BoxIssue.replaceFailed.text, false)
        }
    }
}
