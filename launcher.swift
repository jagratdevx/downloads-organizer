import Foundation

let home = NSHomeDirectory()
let task = Process()
task.executableURL = URL(fileURLWithPath: "/usr/bin/python3")
task.arguments = [home + "/.downloads-organizer/organize.py"]
do {
    try task.run()
    task.waitUntilExit()
    exit(task.terminationStatus)
} catch {
    fputs("launcher error: \(error)\n", stderr)
    exit(1)
}
