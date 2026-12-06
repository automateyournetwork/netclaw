import Flutter
import UIKit
import os

class SceneDelegate: FlutterSceneDelegate {
  private let linkLog = Logger(subsystem: "ca.automateyournetwork.netclaw.mobile", category: "ApprovalLinks")

  override func scene(_ scene: UIScene, openURLContexts contexts: Set<UIOpenURLContext>) {
    let allowed = contexts.filter { context in
      let url = context.url
      guard url.scheme?.lowercased() == "netclaw", url.host?.lowercased() == "approvals" else {
        return true
      }
      // The OS can navigate to the inbox. A URL never supplies approval authority.
      guard url.absoluteString == "netclaw://approvals" || url.absoluteString == "netclaw://approvals/" else {
        linkLog.notice("Rejected approval URL with additional fields")
        return false
      }
      linkLog.info("Received approval inbox URL")
      return true
    }
    if !allowed.isEmpty {
      super.scene(scene, openURLContexts: Set(allowed))
    }
  }
}
