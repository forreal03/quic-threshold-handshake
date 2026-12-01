import Foundation
import Security

final class D: NSObject, URLSessionDelegate, URLSessionTaskDelegate {
    let anchor: SecCertificate
    var proto = "-"; var tls = "-"; var trustAsked = false; var trustOK = false
    init(caPath: String) {
        let pem = try! String(contentsOfFile: caPath)
        let b64 = pem.split(separator: "\n").filter { !$0.hasPrefix("-----") }.joined()
        anchor = SecCertificateCreateWithData(nil, Data(base64Encoded: b64)! as CFData)!
    }
    func urlSession(_ s: URLSession, didReceive c: URLAuthenticationChallenge,
                    completionHandler: @escaping (URLSession.AuthChallengeDisposition, URLCredential?) -> Void) {
        guard c.protectionSpace.authenticationMethod == NSURLAuthenticationMethodServerTrust,
              let trust = c.protectionSpace.serverTrust else { completionHandler(.performDefaultHandling, nil); return }
        trustAsked = true
        SecTrustSetAnchorCertificates(trust, [anchor] as CFArray)
        SecTrustSetAnchorCertificatesOnly(trust, true)
        var err: CFError?
        trustOK = SecTrustEvaluateWithError(trust, &err)
        if trustOK { completionHandler(.useCredential, URLCredential(trust: trust)) }
        else { print("trust error:", err as Any); completionHandler(.cancelAuthenticationChallenge, nil) }
    }
    func urlSession(_ s: URLSession, task: URLSessionTask, didFinishCollecting m: URLSessionTaskMetrics) {
        if let t = m.transactionMetrics.last {
            proto = t.networkProtocolName ?? "-"
            if let v = t.negotiatedTLSProtocolVersion { tls = String(format: "0x%04x", v.rawValue) }
        }
    }
}

let args = CommandLine.arguments
let url = URL(string: args[1])!, h3 = args[3] == "h3"
let d = D(caPath: args[2])
let cfg = URLSessionConfiguration.ephemeral
cfg.timeoutIntervalForRequest = 8
let session = URLSession(configuration: cfg, delegate: d, delegateQueue: nil)
var req = URLRequest(url: url)
req.assumesHTTP3Capable = h3
let sem = DispatchSemaphore(value: 0)
var line = ""
session.dataTask(with: req) { data, resp, err in
    if let e = err as NSError? { line = "ERROR domain=\(e.domain) code=\(e.code) \(e.localizedDescription)" }
    else { line = "HTTP \((resp as! HTTPURLResponse).statusCode) body=\(String(data: data ?? Data(), encoding: .utf8)!.trimmingCharacters(in: .whitespacesAndNewlines))" }
    sem.signal()
}.resume()
sem.wait()
session.finishTasksAndInvalidate()
Thread.sleep(forTimeInterval: 0.3)
print("\(args[3]) \(url.absoluteString) -> \(line) | proto=\(d.proto) tls=\(d.tls) trustAsked=\(d.trustAsked) trustOK=\(d.trustOK)")
