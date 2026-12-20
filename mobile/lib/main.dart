import 'package:flutter/material.dart';

import 'api.dart';
import 'screens.dart';

void main() => runApp(const RgtApp());

const _navy = Color(0xFF101C33);
const _amber = Color(0xFFD98A1F);

class RgtApp extends StatelessWidget {
  const RgtApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'RGT Call Manager',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(seedColor: _navy),
        appBarTheme: const AppBarTheme(
          backgroundColor: _navy,
          foregroundColor: Colors.white,
          centerTitle: false,
        ),
        useMaterial3: true,
      ),
      home: const LoginScreen(),
    );
  }
}

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  // Build ke waqt: flutter build apk --dart-define=API_BASE=https://...
  static const _defaultBase =
      String.fromEnvironment('API_BASE', defaultValue: 'https://calls.yourdomain.com');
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
      backgroundColor: _navy,
      body: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: Card(
            child: Padding(
              padding: const EdgeInsets.all(22),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(children: [
                    Container(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                      decoration: BoxDecoration(
                        color: _amber,
                        borderRadius: BorderRadius.circular(8),
                      ),
                      child: const Text('RGT',
                          style: TextStyle(fontWeight: FontWeight.w800)),
                    ),
                    const SizedBox(width: 10),
                    const Expanded(
                      child: Text('Gola Gaddi Call Manager',
                          style: TextStyle(fontSize: 17, fontWeight: FontWeight.w700)),
                    ),
                  ]),
                  const SizedBox(height: 18),
                  TextField(
                    controller: _server,
                    decoration: const InputDecoration(
                      labelText: 'Server URL',
                      hintText: 'https://calls.yourdomain.com',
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
                    Text(_error!, style: const TextStyle(color: Colors.red)),
                  ],
                  const SizedBox(height: 18),
                  FilledButton(
                    onPressed: _busy ? null : _submit,
                    child: _busy
                        ? const SizedBox(
                            height: 18,
                            width: 18,
                            child: CircularProgressIndicator(strokeWidth: 2))
                        : const Text('Login'),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key, required this.api});
  final Api api;

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  int _tab = 0;

  @override
  Widget build(BuildContext context) {
    final screens = [
      DashboardTab(api: widget.api),
      CallsTab(api: widget.api),
      PlanTab(api: widget.api),
      EnquiriesTab(api: widget.api),
    ];
    return Scaffold(
      appBar: AppBar(
        title: Text(['Dashboard', 'Call records', 'Outbound plan', 'Enquiries'][_tab]),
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
      body: IndexedStack(index: _tab, children: screens),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (index) => setState(() => _tab = index),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.speed), label: 'Dashboard'),
          NavigationDestination(icon: Icon(Icons.call), label: 'Calls'),
          NavigationDestination(icon: Icon(Icons.list_alt), label: 'Plan'),
          NavigationDestination(icon: Icon(Icons.inbox), label: 'Enquiries'),
        ],
      ),
    );
  }
}
