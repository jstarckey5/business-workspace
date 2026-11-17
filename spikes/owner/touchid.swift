// THROWAWAY, OPTIONAL probe for the human-presence factor (O-12, spec 01c item 5, step 5.6).
// Asks macOS (LocalAuthentication) to confirm a person is at the machine with Touch ID. It writes nothing,
// reads no file and calls no network. Run it from your own terminal, then ask an agent session to run the same
// command and record what happens.
//
// usage: swift spikes/owner/touchid.swift
// exit:  0 presence confirmed, 3 Touch ID unavailable here, 5 not confirmed (cancelled, failed or no touch)
import Foundation
import LocalAuthentication

let context = LAContext()
var availability: NSError?
guard context.canEvaluatePolicy(.deviceOwnerAuthenticationWithBiometrics, error: &availability) else {
    print("UNAVAILABLE: \(availability?.localizedDescription ?? "Touch ID cannot be used in this session")")
    exit(3)
}
let done = DispatchSemaphore(value: 0)
var confirmed = false
context.evaluatePolicy(.deviceOwnerAuthenticationWithBiometrics,
                       localizedReason: "Throwaway check 01c: confirm that you are at this Mac") { ok, error in
    confirmed = ok
    if !ok { print("NOT CONFIRMED: \(error?.localizedDescription ?? "unknown")") }
    done.signal()
}
done.wait()
if confirmed {
    print("PRESENCE CONFIRMED")
    exit(0)
}
exit(5)
