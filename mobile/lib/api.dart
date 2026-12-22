import 'dart:convert';

import 'package:flutter/services.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

class ApiException implements Exception {
  ApiException(this.message);
  final String message;
  @override
  String toString() => message;
}

/// RGT Call Manager backend ka client — session cookie par chalta hai.
class Api {
  /// Server URL app me bake hai — user ko dikhta nahi.
  static const bakedBase = String.fromEnvironment(
    'API_BASE',
    defaultValue: 'https://rgt-call-manager.onrender.com',
  );

  /// Device par override (logo ko dabaye rakh kar set hota hai) — TLS/DNS
  /// problem aane par URL badalne ka rasta.
  static String? overrideBase;

  /// Native (Kotlin) file picker — platform channel.
  static const _picker = MethodChannel('rgt/file');

  Api();

  String get baseUrl =>
      (overrideBase != null && overrideBase!.trim().isNotEmpty)
          ? overrideBase!.trim().replaceAll(RegExp(r'/$'), '')
          : bakedBase;

  static Future<void> loadOverride() async {
    final prefs = await SharedPreferences.getInstance();
    final saved = prefs.getString(_kOverride);
    if (saved != null && saved.isNotEmpty) overrideBase = saved;
  }

  static Future<void> setOverride(String? url) async {
    final prefs = await SharedPreferences.getInstance();
    if (url == null || url.trim().isEmpty) {
      overrideBase = null;
      await prefs.remove(_kOverride);
      return;
    }
    overrideBase = url.trim().replaceAll(RegExp(r'/$'), '');
    await prefs.setString(_kOverride, overrideBase!);
  }
  String? _cookie;

  static const _kBase = 'rgt_base_url';
  static const _kOverride = 'rgt_base_override';
  static const _kCookie = 'rgt_cookie';

  bool get isLoggedIn => _cookie != null;

  /// Server zinda hai ya nahi + kitna slow — login screen ka status dot.
  Future<Map<String, dynamic>> healthProbe() async {
    final first = await _probe(baseUrl);
    if (first['ok'] == true) return first;

    // override (purana/galat URL) fail ho to baked URL par wapas aao —
    // user ko dobara URL bharne ki zaroorat nahi padegi.
    if (overrideBase != null && overrideBase!.isNotEmpty) {
      final baked = await _probe(bakedBase);
      if (baked['ok'] == true) {
        overrideBase = null;
        try {
          final prefs = await SharedPreferences.getInstance();
          await prefs.remove(_kOverride);
        } catch (_) {}
        return baked;
      }
    }
    return first;
  }

  Future<Map<String, dynamic>> _probe(String base) async {
    final watch = Stopwatch()..start();
    try {
      final res = await http
          .get(Uri.parse('$base/api/health'))
          .timeout(const Duration(seconds: 10));
      watch.stop();
      return {'ok': res.statusCode == 200, 'ms': watch.elapsedMilliseconds, 'base': base};
    } catch (e) {
      watch.stop();
      return {'ok': false, 'ms': watch.elapsedMilliseconds, 'error': '$e', 'base': base};
    }
  }

  /// Phone se file chunna (CSV/XLSX/audio) — native picker se path milta hai.
  Future<String?> pickFile(String mime) async {
    try {
      return await _picker.invokeMethod<String>('pick', {'mime': mime});
    } on MissingPluginException {
      throw ApiException('Is build me file picker nahi hai — dashboard se upload karein');
    } on PlatformException catch (e) {
      throw ApiException(e.message ?? 'File pick nahi hui');
    }
  }

  // ------------------------------------------------------------- session
  static Future<String?> savedBaseUrl() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getString(_kBase);
  }

  Future<void> saveBaseUrl() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_kBase, baseUrl);
  }

  Future<bool> login(String username, String password) async {
    // Server 303 + Set-Cookie deta hai. Redirect follow karne par http package
    // sirf final response ke headers deta hai, isliye cookie kho jata hai.
    final client = http.Client();
    try {
      final request = http.Request('POST', Uri.parse('$baseUrl/login'))
        ..followRedirects = false
        ..headers['Content-Type'] = 'application/x-www-form-urlencoded'
        ..bodyFields = {'username': username, 'password': password};
      final streamed = await client.send(request);
      final res = await http.Response.fromStream(streamed);

      final raw = res.headers['set-cookie'] ?? '';
      final cookie = raw.split(';').first.trim();
      if (!cookie.startsWith('rgt_session=')) return false;

      _cookie = cookie;
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(_kCookie, cookie);
      return true;
    } finally {
      client.close();
    }
  }

  Future<void> logout() async {
    _cookie = null;
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove(_kCookie);
  }

  // ------------------------------------------------------------- helpers
  Map<String, String> _headers({bool json = false}) => {
        if (json) 'Content-Type': 'application/json',
        if (_cookie != null) 'Cookie': _cookie!,
      };

  Map<String, dynamic> _decode(http.Response res) {
    if (res.statusCode == 401 || res.statusCode == 307) {
      throw ApiException('Login expire ho gaya — dobara login karein');
    }
    if (res.statusCode >= 400) {
      String detail = 'Server error (${res.statusCode})';
      try {
        final body = jsonDecode(utf8.decode(res.bodyBytes));
        if (body is Map) {
          if (body['detail'] != null) detail = '${body['detail']}';
          if (body['error'] != null) {
            detail = body['detail'] != null
                ? '${body['detail']} — ${body['error']}'
                : '${body['error']}';
          }
        }
      } catch (_) {}
      throw ApiException(detail);
    }
    final text = utf8.decode(res.bodyBytes);
    if (text.isEmpty) return {};
    final decoded = jsonDecode(text);
    return decoded is Map<String, dynamic> ? decoded : {'data': decoded};
  }

  Future<Map<String, dynamic>> _get(String path) async {
    final res = await http.get(Uri.parse('$baseUrl$path'), headers: _headers());
    return _decode(res);
  }

  Future<Map<String, dynamic>> _postForm(
      String path, Map<String, String> body) async {
    final res = await http.post(
      Uri.parse('$baseUrl$path'),
      headers: {..._headers(), 'Content-Type': 'application/x-www-form-urlencoded'},
      body: body,
    );
    return _decode(res);
  }

  Future<Map<String, dynamic>> _patchJson(
      String path, Map<String, dynamic> body) async {
    final res = await http.patch(
      Uri.parse('$baseUrl$path'),
      headers: {..._headers(), 'Content-Type': 'application/json'},
      body: jsonEncode(body),
    );
    return _decode(res);
  }

  Future<Map<String, dynamic>> _postJson(
      String path, Map<String, dynamic> body) async {
    final res = await http.post(
      Uri.parse('$baseUrl$path'),
      headers: {..._headers(), 'Content-Type': 'application/json'},
      body: jsonEncode(body),
    );
    return _decode(res);
  }

  Future<Map<String, dynamic>> _patchForm(
      String path, Map<String, String> body) async {
    final res = await http.patch(
      Uri.parse('$baseUrl$path'),
      headers: {..._headers(), 'Content-Type': 'application/x-www-form-urlencoded'},
      body: body,
    );
    return _decode(res);
  }

  Future<Map<String, dynamic>> _delete(String path) async {
    final res = await http.delete(Uri.parse('$baseUrl$path'), headers: _headers());
    return _decode(res);
  }

  Future<Map<String, dynamic>> _postFile(
      String path, String filePath, Map<String, String> fields) async {
    final request = http.MultipartRequest('POST', Uri.parse('$baseUrl$path'));
    if (_cookie != null) request.headers['Cookie'] = _cookie!;
    request.fields.addAll(fields);
    request.files.add(await http.MultipartFile.fromPath('file', filePath));
    final streamed = await request.send();
    final res = await http.Response.fromStream(streamed);
    return _decode(res);
  }

  // ------------------------------------------------------------- data
  Future<Map<String, dynamic>> stats() => _get('/api/stats');

  Future<Map<String, dynamic>> me() => _get('/api/me');

  Future<Map<String, dynamic>> info() => _get('/api/info');

  Future<List<Map<String, dynamic>>> calls({int days = 30, String status = ''}) async {
    final query = '/api/calls?days=$days${status.isEmpty ? '' : '&status=$status'}';
    final data = await _get(query);
    return (data['calls'] as List).cast<Map<String, dynamic>>();
  }

  Future<List<Map<String, dynamic>>> plan({String status = ''}) async {
    final data = await _get('/api/plan${status.isEmpty ? '' : '?status=$status'}');
    return (data['items'] as List).cast<Map<String, dynamic>>();
  }

  Future<void> setPlanStatus(int id, String status) async {
    await _postForm('/api/plan/$id/status', {'status': status});
  }

  Future<Map<String, dynamic>> generatePlan() => _postForm('/api/plan/generate', {});

  Future<List<Map<String, dynamic>>> enquiries({String status = '', String group = 'app'}) async {
    final q = <String>[
      if (status.isNotEmpty) 'status=$status',
      if (group.isNotEmpty) 'group=$group',
    ].join('&');
    final data = await _get('/api/enquiries${q.isEmpty ? '' : '?$q'}');
    return (data['enquiries'] as List).cast<Map<String, dynamic>>();
  }

  Future<Map<String, dynamic>> enquiryDetail(int id) => _get('/api/enquiries/$id');

  // ------------------------------------------------------- MCP bridge (Samvaad)
  Future<Map<String, dynamic>> mcpStatus() => _get('/api/mcp/status');

  Future<List<dynamic>> mcpPlan() async {
    final data = await _get('/api/mcp/plan');
    return (data['items'] as List?) ?? [];
  }

  Future<Map<String, dynamic>> mcpOutbound({
    int? itemId,
    String phone = '',
    String instruction = '',
  }) =>
      _postJson('/api/mcp/outbound', {
        if (itemId != null) 'item_id': itemId,
        if (phone.isNotEmpty) 'phone': phone,
        'instruction': instruction,
      });

  /// Render free instance so raha ho to jagaо — call se pehle.
  Future<bool> warmUp({int tries = 4}) async {
    for (var i = 0; i < tries; i++) {
      final res = await _probe(baseUrl);
      if (res['ok'] == true) return true;
      await Future<void>.delayed(const Duration(seconds: 6));
    }
    return false;
  }

  Future<Map<String, dynamic>> mcpPrompt({int? itemId, String phone = '', String instruction = ''}) =>
      _postJson('/api/mcp/prompt', {
        if (itemId != null) 'item_id': itemId,
        if (phone.isNotEmpty) 'phone': phone,
        'instruction': instruction,
      });

  Future<Map<String, dynamic>> leadFromCall(int callId) =>
      _postJson('/api/mcp/lead-from-call/$callId', {});

  // ------------------------------------------------ live calls (console jaisa)
  Future<List<dynamic>> liveCalls() async {
    final data = await _get('/api/mcp/live');
    return (data['calls'] as List?) ?? [];
  }

  Future<Map<String, dynamic>> liveDetail(int callId) => _get('/api/mcp/live/$callId');

  Future<Map<String, dynamic>> liveSuggest(int callId) =>
      _postJson('/api/mcp/live/$callId/suggest', {});

  Future<Map<String, dynamic>> sendLiveInstruction(int callId, String instruction) =>
      _postJson('/api/mcp/live/$callId/instruction', {'instruction': instruction});

  Future<Map<String, dynamic>> planItem(int id) => _get('/api/mcp/plan/$id');

  Future<Map<String, dynamic>> planPatch(int id, Map<String, dynamic> body) =>
      _patchJson('/api/mcp/plan/$id', body);

  Future<Map<String, dynamic>> planAi({int limit = 25}) =>
      _postJson('/api/mcp/plan/ai', {'limit': limit});

  Future<Map<String, dynamic>> callDetail(int id) async {
    final data = await _get('/api/mcp/call/$id');
    return (data['call'] as Map?)?.cast<String, dynamic>() ?? {};
  }

  Future<List<dynamic>> mcpCalls() async {
    final data = await _get('/api/mcp/calls');
    return (data['items'] as List?) ?? [];
  }

  Future<Map<String, dynamic>> saveInstruction(int callId, String instruction) =>
      _postJson('/api/mcp/instruction',
          {'call_id': callId, 'instruction': instruction});

  // --------------------------------------------------------- KB training
  Future<List<dynamic>> kbDrafts() async {
    final data = await _get('/api/kb/drafts');
    return (data['items'] as List?) ?? [];
  }

  Future<Map<String, dynamic>> approveDraft(int id) =>
      _postJson('/api/kb/drafts/$id/approve', {});

  Future<Map<String, dynamic>> rejectDraft(int id) =>
      _postJson('/api/kb/drafts/$id/reject', {});

  Future<Map<String, dynamic>> trainText(String text, {String title = ''}) =>
      _postJson('/api/kb/train/text', {'text': text, 'title': title});

  Future<Map<String, dynamic>> trainPdf(String path) =>
      _postFile('/api/kb/train/pdf', path, {'title': path.split('/').last});

  Future<Map<String, dynamic>> trainCall(int callId) =>
      _postJson('/api/kb/train/call', {'call_id': callId});

  Future<void> answerEnquiry(int id, String answer) async {
    await _postForm('/api/enquiries/$id/answer', {'answer': answer});
  }

  // ------------------------------------------------------------- users
  Future<List<Map<String, dynamic>>> users() async {
    final data = await _get('/api/users');
    return (data['users'] as List).cast<Map<String, dynamic>>();
  }

  Future<void> createUser(String username, String password, String role) async {
    await _postForm('/api/users',
        {'username': username, 'password': password, 'role': role});
  }

  Future<void> updateUser(int id, {String? username, String? password, String? role}) async {
    await _patchForm('/api/users/$id', {
      if (username != null && username.isNotEmpty) 'username': username,
      if (password != null && password.isNotEmpty) 'password': password,
      if (role != null && role.isNotEmpty) 'role': role,
    });
  }

  Future<void> deleteUser(int id) async {
    await _delete('/api/users/$id');
  }

  // ------------------------------------------------------------- knowledge base
  Future<List<Map<String, dynamic>>> kbEntries({String search = ''}) async {
    final data = await _get('/api/kb${search.isEmpty ? '' : '?q=$search'}');
    return (data['entries'] as List).cast<Map<String, dynamic>>();
  }

  Future<void> addKb(String question, String answer, String category, String tags) async {
    await _postForm('/api/kb', {
      'question': question,
      'answer': answer,
      'category': category,
      'tags': tags,
    });
  }

  Future<void> updateKb(int id, String question, String answer, String category) async {
    await _patchForm('/api/kb/$id',
        {'question': question, 'answer': answer, 'category': category});
  }

  Future<void> deleteKb(int id) async {
    await _delete('/api/kb/$id');
  }

  Future<Map<String, dynamic>> uploadKb(String filePath, String source) async {
    return _postFile('/api/kb/upload', filePath, {'source': source});
  }

  // ------------------------------------------------------------- audio + reset
  Future<Map<String, dynamic>> uploadAudio(String filePath, String phone) async {
    return _postFile('/api/audio', filePath, {'phone': phone});
  }

  Future<Map<String, dynamic>> resetData() async {
    return _postForm('/api/admin/reset', {'confirm': 'RESET'});
  }
}
