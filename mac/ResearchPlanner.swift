import Foundation
import FoundationModels

@available(macOS 26, *)
@Generable
struct ResearchPlan: Encodable {
    @Guide(description: "Up to four short phrases describing industries or services the target companies provide.")
    var industries: [String]
    @Guide(description: "Up to four relevant job title phrases that could be found verbatim on a company team page.")
    var roles: [String]
    @Guide(description: "Up to four neutral, specific phrases a company might publish that would indicate a business need for this product. Do not use personal information.")
    var signals: [String]
}

@main
struct ResearchPlanner {
    static func main() async {
        guard #available(macOS 26, *) else { exit(2) }
        guard case .available = SystemLanguageModel.default.availability else { exit(2) }
        if CommandLine.arguments.contains("--available") { return }
        do {
            let brief = FileHandle.standardInput.readDataToEndOfFile()
            guard brief.count <= 6000, let text = String(data: brief, encoding: .utf8) else { exit(2) }
            let session = LanguageModelSession(instructions: """
                Turn a B2B prospecting brief into short English search phrases for public company research.
                Prefer singular job title phrases or clear synonyms. Retain the buyer's explicit target sector.
                Use a phrase only when it follows from the brief. Return an empty list if unclear.
                Never invent companies, people, contact details, URLs, or evidence.
                """)
            let response = try await session.respond(to: text, generating: ResearchPlan.self)
            try FileHandle.standardOutput.write(contentsOf: JSONEncoder().encode(response.content))
        } catch {
            exit(2)
        }
    }
}
