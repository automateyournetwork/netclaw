import 'package:flutter/material.dart';
import 'package:webview_flutter/webview_flutter.dart';

import 'catclaw_client.dart';

/// Only the Border's own origin (https, same host and port) may load in the in-app browser. Everything else is refused.
bool isAllowedWebUrl(Uri origin, String url) {
  if (url == 'about:blank') return true;
  final u = Uri.tryParse(url);
  if (u == null || u.scheme != 'https') return false;
  return u.host == origin.host && u.port == origin.port;
}

/// Full-fidelity /edge, /edge/viz and /chat inside the app. The page is loaded with a short-lived Edge session cookie that the
/// Border minted for THIS enrolled device (its device key signed a challenge); the switch password is never involved. No
/// JavaScript channel is registered, so the page cannot call into the app, and navigation off the Border's origin is blocked.
/// When the session ends (10 minutes, or the phone is revoked) the page shows the Edge sign-in; reopening this screen renews it.
class CatClawWebScreen extends StatefulWidget {
  final CatClawClient client;
  final String path; // /edge, /edge/viz, /chat
  final String title;
  final bool write;
  final Future<bool> Function()? confirm;
  const CatClawWebScreen({
    super.key,
    required this.client,
    required this.path,
    required this.title,
    this.write = false,
    this.confirm,
  });

  @override
  State<CatClawWebScreen> createState() => _CatClawWebScreenState();
}

class _CatClawWebScreenState extends State<CatClawWebScreen> {
  WebViewController? _controller;
  String? _error;

  @override
  void initState() {
    super.initState();
    _open();
  }

  Future<void> _open() async {
    try {
      final s = await widget.client.webSession(write: widget.write, confirm: widget.confirm);
      final origin = widget.client.origin;
      await WebViewCookieManager().setCookie(
        WebViewCookie(name: s.cookieName, value: s.cookieValue, domain: origin.host, path: '/'),
      );
      final c = WebViewController()
        ..setJavaScriptMode(JavaScriptMode.unrestricted)
        ..setNavigationDelegate(
          NavigationDelegate(
            onNavigationRequest: (r) => isAllowedWebUrl(origin, r.url)
                ? NavigationDecision.navigate
                : NavigationDecision.prevent,
          ),
        );
      await c.loadRequest(origin.replace(path: widget.path));
      if (mounted) setState(() => _controller = c);
    } on CatClawException catch (e) {
      if (mounted) setState(() => _error = e.message);
    } catch (_) {
      if (mounted) setState(() => _error = 'Could not open the page.');
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: Text(widget.title),
      actions: [IconButton(icon: const Icon(Icons.refresh), onPressed: () { setState(() { _controller = null; _error = null; }); _open(); })],
    ),
    body: _error != null
        ? Center(child: Padding(padding: const EdgeInsets.all(24), child: Text(_error!)))
        : _controller == null
        ? const Center(child: CircularProgressIndicator())
        : WebViewWidget(controller: _controller!),
  );
}
