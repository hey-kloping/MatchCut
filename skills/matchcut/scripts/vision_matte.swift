// Build with: swiftc -O scripts/vision_matte.swift -o vision-matte
import CoreImage
import Darwin
import Foundation
import ImageIO
import Vision

let usage = """
Usage: vision-matte inDir outDir [--person] [--instance N] [--crop X Y W H]
Read upright PNG frames in numeric filename order. Write matching grayscale masks
to a new directory (white = foreground). All detected instances are kept by default.
Use --person to detect people only. Add --instance N to select one detected ID.
Instance IDs are local to each frame. Check the log and masks for identity changes.
Use --crop to detect inside a fixed rectangle in pixels from the top left.
Output masks keep the full input size and are black outside the rectangle.
"""

struct Failure: LocalizedError {
    let message: String
    init(_ message: String) { self.message = message }
    var errorDescription: String? { message }
}

@available(macOS 14.0, *)
func segment(_ frame: URL, to output: URL, person: Bool, instance: Int?, crop: CGRect?,
             context: CIContext) throws {
    guard let source = CGImageSourceCreateWithURL(frame as CFURL, nil),
          CGImageSourceGetType(source) as String? == "public.png",
          CGImageSourceGetCount(source) == 1,
          let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else {
        throw Failure("Expected a readable, single-frame PNG")
    }
    let metadata = CGImageSourceCopyPropertiesAtIndex(source, 0, nil) as? [CFString: Any]
    guard (metadata?[kCGImagePropertyOrientation] as? Int ?? 1) == 1 else {
        throw Failure("Bake orientation into the input pixels first")
    }
    let bounds = CGRect(x: 0, y: 0, width: image.width, height: image.height)
    let region = crop ?? bounds
    guard bounds.contains(region), let input = image.cropping(to: region) else {
        throw Failure("Crop falls outside \(image.width) × \(image.height) frame")
    }
    let handler = VNImageRequestHandler(cgImage: input, orientation: .up)
    let observation: VNInstanceMaskObservation?
    if person {
        let request = VNGeneratePersonInstanceMaskRequest()
        try handler.perform([request])
        observation = request.results?.first
    } else {
        let request = VNGenerateForegroundInstanceMaskRequest()
        try handler.perform([request])
        observation = request.results?.first
    }
    guard let result = observation, !result.allInstances.isEmpty else {
        throw Failure(person ? "No people detected" : "No foreground instances detected")
    }
    let ids = result.allInstances
    print("\(frame.lastPathComponent) instances=\(Array(ids))")
    if let id = instance, !ids.contains(id) {
        throw Failure("Instance \(id) missing. Available IDs: \(Array(ids))")
    }
    let selected = instance.map { IndexSet(integer: $0) } ?? ids
    let buffer = try result.generateScaledMaskForImage(forInstances: selected, from: handler)
    var mask = CIImage(cvPixelBuffer: buffer, options: [.colorSpace: NSNull()])
    guard mask.extent.size == region.size else { throw Failure("Unexpected mask dimensions") }
    if crop != nil {
        // Core Image measures Y upwards from the bottom of the image.
        let offset = CGAffineTransform(translationX: region.minX, y: bounds.height - region.maxY)
        let black = CIImage(color: .black).cropped(to: bounds)
        mask = mask.transformed(by: offset).composited(over: black)
    }
    // Treat coverage as data and avoid a display gamma transform.
    guard let gray = context.createCGImage(mask, from: mask.extent, format: .L8,
                                           colorSpace: CGColorSpaceCreateDeviceGray()),
          gray.width == image.width, gray.height == image.height, gray.bitsPerPixel == 8,
          let bytes = gray.dataProvider?.data, let pixels = CFDataGetBytePtr(bytes) else {
        throw Failure("Failed to render a full-resolution grayscale mask")
    }
    let nonempty = withExtendedLifetime(bytes) {
        (0..<gray.height).contains { y in
            let row = pixels + y * gray.bytesPerRow
            return UnsafeBufferPointer(start: row, count: gray.width).contains { $0 != 0 }
        }
    }
    guard nonempty else { throw Failure("Empty foreground mask") }
    guard !FileManager.default.fileExists(atPath: output.path),
          let dest = CGImageDestinationCreateWithURL(output as CFURL, "public.png" as CFString, 1, nil)
    else { throw Failure("Cannot create mask file or filename collision") }
    CGImageDestinationAddImage(dest, gray, nil)
    guard CGImageDestinationFinalize(dest) else { throw Failure("Cannot write mask PNG") }
}

@available(macOS 14.0, *)
func run(_ args: [String]) throws {
    guard args.count >= 2 else { throw Failure(usage) }
    var person = false
    var instance: Int?
    var crop: CGRect?
    var options = args.dropFirst(2).makeIterator()
    while let option = options.next() {
        switch option {
        case "--person" where !person:
            person = true
        case "--instance" where instance == nil:
            guard let value = options.next(), let id = Int(value), id > 0, id < Int.max
            else { throw Failure("--instance needs a positive integer\n\(usage)") }
            instance = id
        case "--crop" where crop == nil:
            guard let x = options.next().flatMap(Int.init), x >= 0,
                  let y = options.next().flatMap(Int.init), y >= 0,
                  let w = options.next().flatMap(Int.init), w > 0,
                  let h = options.next().flatMap(Int.init), h > 0
            else { throw Failure("--crop needs nonnegative X Y and positive W H in pixels\n\(usage)") }
            crop = CGRect(x: x, y: y, width: w, height: h)
        default:
            throw Failure("Unknown or duplicate option: \(option)\n\(usage)")
        }
    }
    let fm = FileManager.default
    let input = URL(fileURLWithPath: args[0], isDirectory: true)
    let output = URL(fileURLWithPath: args[1], isDirectory: true).standardizedFileURL
    guard !fm.fileExists(atPath: output.path) else { throw Failure("Refusing to overwrite \(output.path)") }
    let frames = try fm.contentsOfDirectory(at: input, includingPropertiesForKeys: nil, options: .skipsHiddenFiles)
        .filter { $0.pathExtension.lowercased() == "png" }
        .sorted { $0.lastPathComponent.compare($1.lastPathComponent, options: .numeric) == .orderedAscending }
    guard !frames.isEmpty else { throw Failure("No input PNG frames in \(input.path)") }

    let parent = output.deletingLastPathComponent()
    try fm.createDirectory(at: parent, withIntermediateDirectories: true)
    let stage = parent.appendingPathComponent(".vision-matte-\(UUID().uuidString)", isDirectory: true)
    try fm.createDirectory(at: stage, withIntermediateDirectories: false)
    defer { try? fm.removeItem(at: stage) }
    let context = CIContext(options: [.useSoftwareRenderer: true, .workingColorSpace: NSNull()])
    for frame in frames {
        do {
            try autoreleasepool {
                let path = stage.appendingPathComponent(frame.lastPathComponent)
                try segment(frame, to: path, person: person, instance: instance, crop: crop, context: context)
            }
        } catch {
            throw Failure("\(frame.lastPathComponent): \(error.localizedDescription)")
        }
    }
    // Atomic publication also refuses a destination created during processing.
    guard renamex_np(stage.path, output.path, UInt32(RENAME_EXCL)) == 0 else {
        throw Failure("Cannot publish masks: \(String(cString: strerror(errno)))")
    }
    print("Wrote \(frames.count) masks to \(output.path)")
}

do {
    let args = Array(CommandLine.arguments.dropFirst())
    if args == ["--help"] || args == ["-h"] { print(usage) }
    else if #available(macOS 14.0, *) { try run(args) }
    else { throw Failure("Vision foreground masks require macOS 14 or newer") }
} catch {
    FileHandle.standardError.write(Data("vision-matte: \(error.localizedDescription)\n".utf8))
    exit(1)
}
