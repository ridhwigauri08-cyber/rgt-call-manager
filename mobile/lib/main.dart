import 'package:flutter/material.dart';

import 'api.dart';
import 'screens.dart';

void main() => runApp(const RgtApp());

const kBrandNavy = Color(0xFF0F1D38);
const kBrandAmber = Color(0xFFD98A1F);
const kBrandTeal = Color(0xFF12796B);

class RgtApp extends StatelessWidget {
  const RgtApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'RGT Call Manager',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        colorScheme: ColorScheme.fromSeed(seedColor: kBrandNavy),
        scaffoldBackgroundColor: const Color(0xFFF4F6FB),
        appBarTheme: const AppBarTheme(
          backgroundColor: kBrandNavy,
          foregroundColor: Colors.white,
          centerTitle: false,
          elevation: 0,
        ),
        filledButtonTheme: FilledButtonThemeData(
          style: FilledButton.styleFrom(backgroundColor: kBrandNavy),
        ),
      ),
      home: const LoginScreen(),
    );
  }
}

// ------------------------------------------------------------------ login
class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  static const _defaultBase =
      String.fromEnvironment('API_BASE', defaultValue: 'https://rgt-call-manager.onrender.com');

  final _server = TextEditingController(text: _defaultBase);
  final _user = TextEditingController(text: 'admin');
  final _pass = TextEditingController();
  bool _busy = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    Api.savedBaseUrl().then((value) {
      if (value != null && value.isNotEmpty) _server.text = value;
    });
  }

  Future<void> _submit() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    final api = Api(baseUrl: _server.text.trim().replaceAll(RegExp(r'/$'), ''));
    try {
      final ok = await api.login(_user.text.trim(), _pass.text);
      if (!ok) {
        setState(() => _error = 'Username ya password galat hai');
      } else {
        await api.saveBaseUrl();
        if (!mounted) return;
        Navigator.of(context).pushReplacement(
          MaterialPageRoute(builder: (_) => HomeScreen(api: api)),
        );
        return;
      }
    } catch (e) {
      setState(() => _error = 'Server se baat nahi hui: $e');
    }
    if (mounted) setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: kBrandNavy,
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(22),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                ClipRRect(
                  borderRadius: BorderRadius.circular(20),
                  child: Image.asset('assets/app_logo.png', width: 120, height: 120),
                ),
                const SizedBox(height: 14),
                const Text('RGT Call Manager',
                    style: TextStyle(color: Colors.white, fontSize: 24,
                        fontWeight: FontWeight.w800, letterSpacing: 0.3)),
                const SizedBox(height: 6),
                const Text(
                  'An Initiative of RGT Group\nTelhara, Nalanda, Bihar',
                  textAlign: TextAlign.center,
                  style: TextStyle(color: Color(0xFFB9C6DD), fontSize: 13, height: 1.4),
                ),
                const SizedBox(height: 22),
                Card(
                  elevation: 6,
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
                  child: Padding(
                    padding: const EdgeInsets.all(18),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        TextField(
                          controller: _server,
                          decoration: const InputDecoration(
                            labelText: 'Server URL',
                            hintText: 'https://rgt-call-manager.onrender.com',
                          ),
                          keyboardType: TextInputType.url,
                        ),
                        const SizedBox(height: 12),
                        TextField(
                          controller: _user,
                          decoration: const InputDecoration(labelText: 'Username'),
                        ),
                        const SizedBox(height: 12),
                        TextField(
                          controller: _pass,
                          decoration: const InputDecoration(labelText: 'Password'),
                          obscureText: true,
                          onSubmitted: (_) => _submit(),
                        ),
                        if (_error != null) ...[
                          const SizedBox(height: 12),
                          Text(_error!, style: const TextStyle(color: Colors.red, fontSize: 13)),
                        ],
                        const SizedBox(height: 16),
                        FilledButton(
                          onPressed: _busy ? null : _submit,
                          child: _busy
                              ? const SizedBox(
                                  height: 18, width: 18,
                                  child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                              : const Text('Login'),
                        ),
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 18),
                const Text('RGT Gola Gaddi · RGT The Smart Choice · RGT Group',
                    textAlign: TextAlign.center,
                    style: TextStyle(color: Color(0xFF8FA0BE), fontSize: 11)),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

// ------------------------------------------------------------------- home
class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key, required this.api});
  final Api api;

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  int _tab = 0;
  String _role = 'executive';
  String _user = '';

  @override
  void initState() {
    super.initState();
    _loadMe();
  }

  Future<void> _loadMe() async {
    try {
      final data = await widget.api.me();
      if (!mounted) return;
      setState(() {
        _role = '${data['role'] ?? 'executive'}';
        _user = '${data['username'] ?? ''}';
      });
    } catch (_) {}
  }

  @override
  Widget build(BuildContext context) {
    const titles = ['Dashboard', 'Call records', 'Enquiries', 'Outbound plan', 'More'];
    final pages = [
      DashboardTab(api: widget.api),
      CallsTab(api: widget.api),
      EnquiriesTab(api: widget.api),
      PlanTab(api: widget.api),
      MoreTab(api: widget.api, role: _role, username: _user),
    ];

    return Scaffold(
      appBar: AppBar(
        title: Row(
          children: [
            ClipOval(
              child: Image.asset('assets/app_logo.png', width: 30, height: 30,
                  errorBuilder: (_, __, ___) => const SizedBox(width: 30)),
            ),
            const SizedBox(width: 10),
            Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(titles[_tab], style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
                const Text('RGT Call Manager', style: TextStyle(fontSize: 10.5, color: Color(0xFFB9C6DD))),
              ],
            ),
          ],
        ),
        actions: [
          IconButton(
            tooltip: 'Logout',
            icon: const Icon(Icons.logout),
            onPressed: () async {
              await widget.api.logout();
              if (!context.mounted) return;
              Navigator.of(context).pushReplacement(
                MaterialPageRoute(builder: (_) => const LoginScreen()),
              );
            },
          ),
        ],
      ),
      body: IndexedStack(index: _tab, children: pages),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (index) => setState(() => _tab = index),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.dashboard_outlined), selectedIcon: Icon(Icons.dashboard), label: 'Home'),
          NavigationDestination(icon: Icon(Icons.call_outlined), selectedIcon: Icon(Icons.call), label: 'Calls'),
          NavigationDestination(icon: Icon(Icons.inbox_outlined), selectedIcon: Icon(Icons.inbox), label: 'Enquiries'),
          NavigationDestination(icon: Icon(Icons.list_alt_outlined), selectedIcon: Icon(Icons.list_alt), label: 'Plan'),
          NavigationDestination(icon: Icon(Icons.more_horiz), label: 'More'),
        ],
      ),
    );
  }
}
