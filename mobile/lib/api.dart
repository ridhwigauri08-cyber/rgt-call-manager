import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

class ApiException implements Exception {
  ApiException(this.message);
  final String message;
  @override
  String toString() => message;
}

/// Call manager backend ka chhota client.
///
/// Login session cookie par chalta hai (wahi jo dashboard use karta hai).
class Api {
  Api({required this.baseUrl});

  final String baseUrl;
  String? _cookie;

  static const _kBase = 'rgt_base_url';
  static const _kCookie = 'rgt_cookie';

  // ---------------------------------------------------------------- session
  Future<void> loadSaved() async {
    final prefs = await SharedPreferences.getInstance();
    _cookie = prefs.getString(_kCookie);
  }

  static Future<String?> savedBaseUrl() async {
    final prefs = await SharedPreferences.getInstance();
    return prefs.getString(_kBase);
  }

  Future<void> saveBaseUrl() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_kBase, baseUrl);
  }

  bool get isLoggedIn => _cookie != null;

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

  // ---------------------------------------------------------------- helpers
  Map<String, String> _headers({bool json = false}) => {
        if (json) 'Content-Type': 'application/json',
        if (_cookie != null) 'Cookie': _cookie!,
      };

  Future<Map<String, dynamic>> _get(String path) async {
    final res = await http.get(Uri.parse('$baseUrl$path'), headers: _headers());
    if (res.statusCode == 401 || res.statusCode == 307) {
      throw ApiException('Login expire ho gaya — dobara login karein');
    }
    if (res.statusCode >= 400) {
      throw ApiException('Server error (${res.statusCode})');
    }
    return jsonDecode(utf8.decode(res.bodyBytes)) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> _postForm(
      String path, Map<String, String> body) async {
    final res = await http.post(
      Uri.parse('$baseUrl$path'),
      headers: {..._headers(), 'Content-Type': 'application/x-www-form-urlencoded'},
      body: body,
    );
    if (res.statusCode == 401 || res.statusCode == 307) {
      throw ApiException('Login expire ho gaya — dobara login karein');
    }
    if (res.statusCode >= 400) {
      throw ApiException('Server error (${res.statusCode})');
    }
    return jsonDecode(utf8.decode(res.bodyBytes)) as Map<String, dynamic>;
  }

  // ---------------------------------------------------------------- data
  Future<Map<String, dynamic>> stats() => _get('/api/stats');

  Future<List<Map<String, dynamic>>> calls({int days = 30, String status = ''}) async {
    final query = '/api/calls?days=$days${status.isEmpty ? '' : '&status=$status'}';
    final data = await _get(query);
    return (data['calls'] as List).cast<Map<String, dynamic>>();
  }

  Future<List<Map<String, dynamic>>> plan({String status = ''}) async {
    final query = '/api/plan${status.isEmpty ? '' : '?status=$status'}';
    final data = await _get(query);
    return (data['items'] as List).cast<Map<String, dynamic>>();
  }

  Future<void> setPlanStatus(int id, String status) async {
    await _postForm('/api/plan/$id/status', {'status': status});
  }

  Future<List<Map<String, dynamic>>> enquiries({String status = ''}) async {
    final query = '/api/enquiries${status.isEmpty ? '' : '?status=$status'}';
    final data = await _get(query);
    return (data['enquiries'] as List).cast<Map<String, dynamic>>();
  }

  Future<void> answerEnquiry(int id, String answer) async {
    await _postForm('/api/enquiries/$id/answer', {'answer': answer});
  }
}
