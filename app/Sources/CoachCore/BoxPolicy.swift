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
    case notLocal(String)

    public var text: String {
        switch self {
        case .fieldChanged: return "Field changed \u{2014} rewriting soon"
        case .caretMoved: return "Caret moved \u{2014} keep typing or press \u{2318}R"
        case .badOutput: return "The model answer was unusable \u{2014} press \u{2318}R"
        case .notLocal(let host): return host.isEmpty ? "Server not configured: set serverURL in ~/.config/prompt-coach/config.json \u{2014} your text is unchanged" : "Refused \(host): not on the home network \u{2014} your text is unchanged"
        case .unsafeRead: return "couldn't read the input safely \u{2014} nothing will be written"
        case .targetNotFocused: return "Field not focused \u{2014} click it, then Use it"
        case .serverOffline: return "PC offline \u{2014} your text is unchanged. \u{2318}R to retry"
        case .paused: return "Prompt Coach is off or paused"
        case .excluded: return "This app is excluded"
        case .tooShort: return "Too short to rewrite \u{2014} type more"
        case .tooLong: return "Too long to rewrite \u{2014} your text is unchanged"
        case .noChange: return "Already good \u{2014} nothing to change"
        case .replaceFailed: return "Could not write into this app \u{2014} copy the text by hand"
        }
    }
}

extension BoxPolicy {
    public static let footer = "Dismiss \u{2325}Esc  \u{00B7}  Rewrite \u{2318}R / \u{2325}\u{2318}R  \u{00B7}  Use it \u{2318}\u{21A9}  \u{00B7}  Versions \u{2325}\u{2318}\u{2190}\u{2192}  \u{00B7}  Collapse \u{2325}\u{2318}E  \u{00B7}  Show again \u{2303}\u{2325}B"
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
