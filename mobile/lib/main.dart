import 'package:flutter/material.dart';

import 'api.dart';
import 'screens.dart';

void main() => runApp(const RgtApp());

// Call-center theme: blue + white + grey
const kMatrixBg = Color(0xFFF2F5F9);      // page background (light grey-blue)
const kMatrixBg2 = Color(0xFFE4EBF3);     // gradient end (grey)
const kCardDark = Color(0xFFFFFFFF);      // cards (white)
const kNeon = Color(0xFF1F6FB2);          // primary accent (blue)
const kNeonDim = Color(0xFF2E86C1);       // lighter blue
const kBrandNavy = Color(0xFF10243A);     // text (dark navy-grey)
const kBrandAmber = Color(0xFF5A6B7C);    // secondary (grey)
const kBrandTeal = Color(0xFF4A90C2);     // soft blue
const kGreen = Color(0xFF15803D);
const kRed = Color(0xFFB91C1C);
const kTextDim = Color(0xFF5A6B7C);
const kLine = Color(0xFFD6DEE8);

/// Logo — asset na mile to RGT monogram dikhta hai (kabhi khaali nahi).
class RgtLogo extends StatelessWidget {
  const RgtLogo({super.key, this.size = 96});
  final double size;

  @override
  Widget build(BuildContext context) {
    return ClipOval(
      clipBehavior: Clip.antiAlias,
      child: Image.asset(
        'assets/app_logo.png',
        width: size,
        height: size,
        fit: BoxFit.cover,
        errorBuilder: (_, __, ___) => Container(
          width: size,
          height: size,
          color: kBrandNavy,
          alignment: Alignment.center,
          child: Text('RGT',
              style: TextStyle(
                  color: kBrandAmber,
                  fontSize: size * 0.3,
                  fontWeight: FontWeight.w800,
                  letterSpacing: 1)),
        ),
      ),
    );
  }
}

class RgtApp extends StatelessWidget {
  const RgtApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'RGT Call Manager',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        brightness: Brightness.light,
        colorScheme: const ColorScheme.light(
          primary: kNeon,
          onPrimary: Color(0xFFFFFFFF),
          secondary: kNeonDim,
          surface: kCardDark,
          onSurface: kBrandNavy,
        ),
        scaffoldBackgroundColor: kMatrixBg,
        canvasColor: kMatrixBg,
        cardColor: kCardDark,
        cardTheme: CardThemeData(
          color: kCardDark,
          elevation: 0,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(14),
            side: const BorderSide(color: kLine),
          ),
        ),
        appBarTheme: const AppBarTheme(
          backgroundColor: Color(0xFFFFFFFF),
          foregroundColor: kBrandNavy,
          centerTitle: false,
          elevation: 0,
          surfaceTintColor: Colors.white,
        ),
        filledButtonTheme: FilledButtonThemeData(
          style: FilledButton.styleFrom(
            backgroundColor: kNeon,
            foregroundColor: Colors.white,
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
          ),
        ),
        textButtonTheme: TextButtonThemeData(
          style: TextButton.styleFrom(foregroundColor: kNeon),
        ),
        dividerTheme: DividerThemeData(color: kNeon.withAlpha(20)),
        textTheme: const TextTheme(
          bodyMedium: TextStyle(color: kBrandNavy),
          bodyLarge: TextStyle(color: kBrandNavy),
          titleMedium: TextStyle(color: kBrandNavy),
          bodySmall: TextStyle(color: kTextDim),
        ),
        navigationBarTheme: NavigationBarThemeData(
          backgroundColor: const Color(0xFFFFFFFF),
          surfaceTintColor: Colors.white,
          elevation: 8,
          shadowColor: const Color(0x2210243A),
          indicatorColor: kNeon.withAlpha(30),
          labelBehavior: NavigationDestinationLabelBehavior.alwaysShow,
          iconTheme: WidgetStateProperty.resolveWith((states) {
            if (states.contains(WidgetState.selected)) {
              return const IconThemeData(color: kNeon, size: 24);
            }
            return const IconThemeData(color: Color(0xFF7C8B9A), size: 23);
          }),
          labelTextStyle: WidgetStateProperty.resolveWith((states) {
            if (states.contains(WidgetState.selected)) {
              return const TextStyle(
                  fontSize: 11, fontWeight: FontWeight.w700, color: kNeon);
            }
            return const TextStyle(
                fontSize: 11, fontWeight: FontWeight.w500, color: Color(0xFF5A6B7C));
          }),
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
  final _user = TextEditingController(text: 'admin');
  final _pass = TextEditingController();
  bool _busy = false;
  String? _error;

  // server status: checking | online | slow | offline
  String _status = 'checking';
  int _ms = 0;

  @override
  void initState() {
    super.initState();
    Api.loadOverride().then((_) => _probe());
  }

  Future<void> _serverSettings() async {
    final controller = TextEditingController(text: Api().baseUrl);
    final url = await showDialog<String>(
      context: context,
      builder: (_) => AlertDialog(
        title: const Text('Server setting'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Text(
              'Agar app server se connect na ho (certificate/DNS error), to yahan '
              'Render ka sahi URL daalein.',
              style: TextStyle(fontSize: 12, height: 1.4),
            ),
            const SizedBox(height: 12),
            TextField(controller: controller, decoration: const InputDecoration(labelText: 'Server URL')),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, 'RESET'),
            child: const Text('Default'),
          ),
          TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(context, controller.text), child: const Text('Save')),
        ],
      ),
    );
    if (url == null) return;
    await Api.setOverride(url == 'RESET' ? null : url);
    if (!mounted) return;
    setState(() {});
    _probe();
  }

  Future<void> _probe() async {
    setState(() => _status = 'checking');
    final result = await Api().healthProbe();
    if (!mounted) return;
    setState(() {
      _ms = (result['ms'] as int?) ?? 0;
      if (result['ok'] != true) {
        _status = 'offline';
      } else if (_ms > 2500) {
        _status = 'slow';
      } else {
        _status = 'online';
      }
    });
  }

  Future<void> _submit() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    final api = Api();
    try {
      final ok = await api.login(_user.text.trim(), _pass.text);
      if (!ok) {
        setState(() => _error = 'Username ya password galat hai');
      } else {
        if (!mounted) return;
        Navigator.of(context).pushReplacement(
          MaterialPageRoute(builder: (_) => HomeScreen(api: api)),
        );
        return;
      }
    } catch (e) {
      final text = '$e';
      if (text.contains('CERTIFICATE_VERIFY_FAILED') || text.contains('HandshakeException')) {
        setState(() => _error =
            'Server ka security certificate match nahi kar raha. Logo ko dabaye rakhein '
            'aur Render ka sahi URL daalein.');
      } else if (text.contains('SocketException') || text.contains('Failed host lookup')) {
        setState(() => _error =
            'Server tak nahi pahunch paye. Internet check karein, ya logo ko dabaye rakh kar URL badlein.');
      } else {
        setState(() => _error = 'Server se baat nahi hui: $e');
      }
    }
    if (mounted) setState(() => _busy = false);
  }

  (Color, String) get _statusView {
    switch (_status) {
      case 'online':
        return (kGreen, 'RGT Group ke server se juda gaya hai');
      case 'slow':
        return (kBrandAmber, 'RGT Group ke server se juda gaya hai — thoda slow hai');
      case 'offline':
        return (kRed, 'RGT Group ke server se connection nahi hai');
      default:
        return (Colors.grey, 'RGT Group ke server se jud raha hai…');
    }
  }

  @override
  Widget build(BuildContext context) {
    final (statusColor, statusText) = _statusView;

    return Scaffold(
      backgroundColor: const Color(0xFF0F2A44),
      body: MatrixBackground(
        dark: true,
        child: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(22),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                GestureDetector(
                  onLongPress: _serverSettings,
                  child: const RgtLogo(size: 112),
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
                const SizedBox(height: 16),

                // server status — URL user ko nahi dikhta
                InkWell(
                  onTap: _probe,
                  borderRadius: BorderRadius.circular(999),
                  child: Container(
                    padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 7),
                    decoration: BoxDecoration(
                      color: Colors.white.withAlpha(18),
                      borderRadius: BorderRadius.circular(999),
                      border: Border.all(color: statusColor.withAlpha(120)),
                    ),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Container(
                          width: 9,
                          height: 9,
                          decoration: BoxDecoration(color: statusColor, shape: BoxShape.circle),
                        ),
                        const SizedBox(width: 8),
                        Flexible(
                          child: Text(statusText,
                              style: const TextStyle(color: Colors.white, fontSize: 11.5)),
                        ),
                        if (_status == 'online' || _status == 'slow') ...[
                          const SizedBox(width: 6),
                          Text('${_ms}ms',
                              style: const TextStyle(color: Color(0xFF8FA0BE), fontSize: 10.5)),
                        ],
                      ],
                    ),
                  ),
                ),
                const SizedBox(height: 18),

                Card(
                  elevation: 6,
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
                  child: Padding(
                    padding: const EdgeInsets.all(18),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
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
                          Text(_error!, style: const TextStyle(color: kRed, fontSize: 13)),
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
      ),
    );
  }
}

/// Halka matrix grid + glyph columns — background ke liye.
class MatrixBackground extends StatelessWidget {
  const MatrixBackground({super.key, required this.child, this.dark = false});
  final Widget child;
  /// Login screen ke liye dark — wahan text white hai.
  final bool dark;

  @override
  Widget build(BuildContext context) {
    final colors = dark
        ? const [Color(0xFF0F2A44), Color(0xFF1B3E5C), Color(0xFF0F2A44)]
        : const [kMatrixBg, kMatrixBg2, kMatrixBg];
    return Stack(
      children: [
        Container(
          decoration: BoxDecoration(
            gradient: LinearGradient(
              begin: Alignment.topLeft,
              end: Alignment.bottomRight,
              colors: colors,
            ),
          ),
        ),
        Positioned.fill(
          child: CustomPaint(painter: _MatrixPainter(dark: dark)),
        ),
        child,
      ],
    );
  }
}

class _MatrixPainter extends CustomPainter {
  _MatrixPainter({this.dark = false});
  final bool dark;

  @override
  void paint(Canvas canvas, Size size) {
    final blue = Paint()
      ..shader = RadialGradient(
        colors: [const Color(0xFF2E86C1).withAlpha(dark ? 46 : 30), Colors.transparent],
      ).createShader(Rect.fromCircle(
          center: Offset(size.width * 0.8, size.height * 0.08), radius: size.width * 0.9));
    canvas.drawRect(Offset.zero & size, blue);

    final amber = Paint()
      ..shader = RadialGradient(
        colors: [const Color(0xFF5A6B7C).withAlpha(dark ? 34 : 18), Colors.transparent],
      ).createShader(Rect.fromCircle(
          center: Offset(size.width * 0.1, size.height * 0.88), radius: size.width * 0.85));
    canvas.drawRect(Offset.zero & size, amber);
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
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
    const titles = ['Dashboard', 'Call records', 'Enquiries', 'Outbound plan', 'MCP', 'More'];
    final pages = [
      DashboardTab(api: widget.api),
      CallsTab(api: widget.api),
      EnquiriesTab(api: widget.api),
      PlanTab(api: widget.api),
      McpTab(api: widget.api),
      MoreTab(api: widget.api, role: _role, username: _user),
    ];

    return Scaffold(
      appBar: AppBar(
        toolbarHeight: 64,
        title: Row(
          children: [
            const RgtLogo(size: 36),
            const SizedBox(width: 10),
            Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: const [
                Text('RGT Call Manager',
                    style: TextStyle(
                        fontSize: 17,
                        fontWeight: FontWeight.w800,
                        letterSpacing: 0.2,
                        color: Color(0xFFFFFFFF))),
                SizedBox(height: 1),
                Text('An Initiative of RGT Group Telhara',
                    style: TextStyle(fontSize: 10.5, color: kTextDim)),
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
          NavigationDestination(icon: Icon(Icons.hub_outlined), selectedIcon: Icon(Icons.hub), label: 'MCP'),
          NavigationDestination(icon: Icon(Icons.more_horiz), label: 'More'),
        ],
      ),
    );
  }
}
