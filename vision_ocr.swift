import Foundation
import Vision

let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
request.recognitionLanguages = ["nb-NO", "en-US"]
request.usesLanguageCorrection = false
do {
    try VNImageRequestHandler(url: URL(fileURLWithPath: CommandLine.arguments[1])).perform([request])
} catch {
    FileHandle.standardError.write(Data("Vision OCR failed\n".utf8))
    exit(1)
}

// Group text boxes by baseline and concatenate from left to right.
var rows: [[VNRecognizedTextObservation]] = []
for box in (request.results ?? []).sorted(by: { $0.boundingBox.midY > $1.boundingBox.midY }) {
    if let last = rows.last, abs(last[0].boundingBox.midY - box.boundingBox.midY) < 0.006 {
        rows[rows.count - 1].append(box)
    } else {
        rows.append([box])
    }
}
for row in rows {
    print(row.sorted(by: { $0.boundingBox.minX < $1.boundingBox.minX })
        .compactMap { $0.topCandidates(1).first?.string }.joined(separator: " | "))
}
