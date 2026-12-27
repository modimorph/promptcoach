import Foundation

public enum OnboardingStep: Int, CaseIterable, Sendable {
    case accessibility, inputMonitoring, server, login, tryIt
    public var title: String {
        switch self {
        case .accessibility: return "Accessibility"
        case .inputMonitoring: return "Input Monitoring"
        case .server: return "Rewrite server"
        case .login: return "Open at login"
        case .tryIt: return "Try it"
        }
    }
    public var detail: String {
        switch self {
        case .accessibility: return "Lets Prompt Coach read the text field you type in and paste the better version."
        case .inputMonitoring: return "Lets it see that keys were typed. It never blocks or changes a key."
        case .server: return "Checks that your rewrite server answers."
        case .login: return "Starts Prompt Coach when you log in."
        case .tryIt: return "Type a messy sentence below and wait one second."
        }
    }
}

public enum StepStatus: Equatable, Sendable {
    case done
    case todo
    case waiting(String)
    case offline
    case optionalOff
}

public struct OnboardingInputs: Equatable, Sendable {
    public var ax: Bool
    public var input: Bool
    public var server: Bool?
    public var login: Bool
    public var loginNeedsApproval: Bool
    public var demoWorked: Bool

    public var axFresh: Bool?
    public var inputFresh: Bool?
    public init(ax: Bool = false, input: Bool = false, server: Bool? = nil, login: Bool = false,
                loginNeedsApproval: Bool = false, demoWorked: Bool = false, axFresh: Bool? = nil, inputFresh: Bool? = nil) {
        self.ax = ax; self.input = input; self.server = server; self.login = login
        self.loginNeedsApproval = loginNeedsApproval; self.demoWorked = demoWorked
        self.axFresh = axFresh; self.inputFresh = inputFresh
    }

    public var apiStale: Bool { (axFresh == true && !ax) || (inputFresh == true && !input) }
}

public enum OnboardingAction: Equatable, Sendable {
    case relaunch
    case permissionLost(OnboardingStep)
}

public struct OnboardingMachine: Sendable {

    public static let relaunchDelay: TimeInterval = 2.0

    public private(set) var inputs = OnboardingInputs()

    public let inputAtLaunch: Bool
    private var inputGrantedAt: Date?
    private var relaunchFired = false
    private var staleSince: Date?
    private var seenAX = false, seenInput = false

    public init(inputGrantedAtLaunch: Bool) { inputAtLaunch = inputGrantedAtLaunch }
    public static let staleText = "Granted. Relaunching to pick it up..."

    @discardableResult
    public mutating func update(_ new: OnboardingInputs, now: Date = Date()) -> [OnboardingAction] {
        var out: [OnboardingAction] = []
        if seenAX && !new.ax { out.append(.permissionLost(.accessibility)) }
        if seenInput && !new.input { out.append(.permissionLost(.inputMonitoring)) }
        if new.ax { seenAX = true } else { seenAX = false }
        if new.input { seenInput = true } else { seenInput = false }
        if new.input && !inputAtLaunch {
            if inputGrantedAt == nil { inputGrantedAt = now }
            if !relaunchFired, now.timeIntervalSince(inputGrantedAt!) >= Self.relaunchDelay {
                relaunchFired = true; out.append(.relaunch)
            }
        } else if !new.input { inputGrantedAt = nil; if staleSince == nil { relaunchFired = false } }
        if new.apiStale {
            if staleSince == nil { staleSince = now }
            if !relaunchFired, now.timeIntervalSince(staleSince!) >= Self.relaunchDelay { relaunchFired = true; out.append(.relaunch) }
        } else { staleSince = nil }
        inputs = new
        return out
    }

    public var needsRelaunch: Bool { inputs.input && !inputAtLaunch }

    public func status(_ s: OnboardingStep) -> StepStatus {
        switch s {
        case .accessibility:
            if inputs.ax { return .done }
            return inputs.axFresh == true ? .waiting(Self.staleText) : .todo
        case .inputMonitoring:
            if !inputs.input { return inputs.inputFresh == true ? .waiting(Self.staleText) : .todo }
            return needsRelaunch ? .waiting("Relaunching...") : .done
        case .server: return inputs.server == nil ? .todo : (inputs.server! ? .done : .offline)
        case .login:
            if inputs.login { return .done }
            return inputs.loginNeedsApproval ? .waiting("Approve in System Settings > Login Items") : .optionalOff
        case .tryIt: return inputs.demoWorked ? .done : .todo
        }
    }

    public var current: OnboardingStep? {
        if status(.accessibility) != .done { return .accessibility }
        if status(.inputMonitoring) != .done { return .inputMonitoring }
        if status(.tryIt) != .done { return .tryIt }
        return nil
    }

    public var permissionsReady: Bool { status(.accessibility) == .done && status(.inputMonitoring) == .done }

    public var canFinish: Bool { permissionsReady }

    public static func warning(ax: Bool, input: Bool) -> String? {
        switch (ax, input) {
        case (true, true): return nil
        case (false, false): return "Accessibility and Input Monitoring are off"
        case (false, true): return "Accessibility is off"
        case (true, false): return "Input Monitoring is off"
        }
    }

    public static func shouldShow(ax: Bool, input: Bool, markerExists: Bool) -> Bool {
        !markerExists || !(ax && input)
    }
}
