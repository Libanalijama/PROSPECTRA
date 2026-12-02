import Foundation
import FoundationModels

@available(macOS 26, *)
@Generable
struct ResearchPlan: Encodable {
    @Guide(description: "Up to four short phrases describing industries or services the target companies provide.")
    var industries: [String]
    @Guide(description: "Up to four business role titles responsible for evaluating this kind of product.")
    var roles: [String]
    @Guide(description: "Up to four short phrases naming the tasks a likely customer already performs or offers as a service. Examples are email campaign management, sales funnels, and CRM setup. Avoid product features with no link to buyer activity.")
    var workflows: [String]
    @Guide(description: "Up to four specific, observable changes suggesting purchase timing, such as a team expansion or an announced rollout. Avoid generic qualities.")
    var signals: [String]
}

private struct PlannerBrief: Decodable {
    let product: String
    let industry: String
    let location: String
    let role: String
    let signals: String
}

@main
struct ResearchPlanner {
    static func main() async {
        guard #available(macOS 26, *) else { exit(2) }
        guard case .available = SystemLanguageModel.default.availability else { exit(2) }
        if CommandLine.arguments.contains("--available") { return }
        do {
            let input = FileHandle.standardInput.readDataToEndOfFile()
            guard input.count <= 6000 else { exit(2) }
            let brief = try JSONDecoder().decode(PlannerBrief.self, from: input)
            let fields = [("Product", brief.product), ("Target industry", brief.industry),
                          ("Market location", brief.location), ("Target role", brief.role),
                          ("Buying signals", brief.signals)]
            let text = fields.filter { !$0.1.isEmpty }.map { "\($0.0): \($0.1)" }.joined(separator: "\n")
            let session = LanguageModelSession(instructions: """
                Classify the target market for the product brief using general business categories.
                Describe types of customer organisations and what business functions they perform for themselves or their clients.
                Identify relevant purchasing roles as generic job titles. Preserve explicitly supplied buyer constraints.
                If a target industry is omitted, infer it from the product. If a role is omitted, infer suitable job titles.
                Use short English phrases grounded in the brief. Leave a category empty only when the supplied information cannot support it.
                Return general market categories and job titles only.
                """)
            let response = try await session.respond(to: text, generating: ResearchPlan.self)
            try FileHandle.standardOutput.write(contentsOf: JSONEncoder().encode(response.content))
        } catch {
            exit(2)
        }
    }
}
