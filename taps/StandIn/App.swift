// Stands in for a-Shell: takes the ashell: link, shows the line it was given, and opens the page again the way all.py does.
import SwiftUI

@main struct StandIn: App {
    @State private var line = "nothing yet"
    var body: some Scene {
        WindowGroup {
            VStack(alignment: .leading, spacing: 16) {
                Text("$ " + line).font(.system(.body, design: .monospaced)).accessibilityIdentifier("line")
                Spacer()
            }
            .padding().frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading).background(Color.black).foregroundColor(.green)
            .onOpenURL { url in
                line = url.absoluteString.replacingOccurrences(of: "ashell:", with: "").removingPercentEncoding ?? "?"
                guard line.contains("/all.sh") else { return }
                DispatchQueue.main.asyncAfter(deadline: .now() + 2.5) { UIApplication.shared.open(URL(string: "https://localhost:8443/h/ocr/?installed/3/4.2.0")!) }
            }
        }
    }
}
