import 'dart:async';

import 'package:flutter/material.dart';

import 'api.dart';

const _navy = Color(0xFF0F2233);
const _amber = Color(0xFFF59E0B);
const _green = Color(0xFF16A34A);
const _red = Color(0xFFDC2626);
const _teal = Color(0xFFEA7C0C);
const _card = Color(0xFFFFFFFF);
const _dim = Color(0xFF4A6076);
const _line = Color(0xFFC9D7E5);

const brands = <List<String>>[
  ['assets/brands/rgt_smart_choice.png', 'RGT The Smart Choice'],
  ['assets/brands/rgt_mandi_godi.png', 'RGT Gola Gaddi'],
  ['assets/brands/rgt_nexus_hub.png', 'RGT Nexus Hub'],
  ['assets/brands/rgt_modern_hospital.png', 'RGT Modern Hospital'],
  ['assets/brands/rgt_world_school.png', 'RGT World School'],
  ['assets/brands/velvet_crown.png', 'Velvet Crown Marriage Hall'],
  ['assets/brands/bhojpatra_notebook.png', 'Bhojpatra Notebook'],
  ['assets/brands/sidhnath_mandir_seva.png', 'Baba Sidhhnath Mandir Foundation'],
  ['assets/brands/sidhnath_memorial_foundation.png', 'RGT Memorial Foundation'],
];

Widget _pill(String text, Color color) => Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: color.withAlpha(28),
        borderRadius: BorderRadius.circular(999),
      ),
      child: Text(text, style: TextStyle(fontSize: 11, color: color)),
    );

Color _statusColor(String status) {
  switch (status) {
    case 'answered':
    case 'completed':
    case 'converted':
      return _green;
    case 'missed':
    case 'failed':
    case 'not_interested':
      return _red;
    case 'ringing':
    case 'calling':
      return Colors.blue;
    default:
      return _amber;
  }
}

class _Loader extends StatelessWidget {
  const _Loader();
  @override
  Widget build(BuildContext context) => const Center(child: CircularProgressIndicator());
}

class _ErrorBox extends StatelessWidget {
  const _ErrorBox(this.message, this.onRetry);
  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) => Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.cloud_off, size: 42, color: _red),
              const SizedBox(height: 12),
              Text(message, textAlign: TextAlign.center),
              const SizedBox(height: 16),
              FilledButton(onPressed: onRetry, child: const Text('Retry')),
            ],
          ),
        ),
      );
}

// ------------------------------------------------------------------ dashboard
/// Brands strip — left to right auto scroll (marquee), touch se pause.
class BrandMarquee extends StatefulWidget {
  const BrandMarquee({super.key});

  @override
  State<BrandMarquee> createState() => _BrandMarqueeState();
}

class _BrandMarqueeState extends State<BrandMarquee> {
  final ScrollController _controller = ScrollController();
  Timer? _timer;
  bool _paused = false;

  @override
  void initState() {
    super.initState();
    _timer = Timer.periodic(const Duration(milliseconds: 40), (_) {
      if (_paused || !_controller.hasClients) return;
      final max = _controller.position.maxScrollExtent;
      if (max <= 0) return;
      final next = _controller.offset + 1.4;
      _controller.jumpTo(next >= max ? 0 : next);
    });
  }

  @override
  void dispose() {
    _timer?.cancel();
    _controller.dispose();
    super.dispose();
  }

  Widget _tile(List<String> brand) {
    return Container(
      width: 104,
      padding: const EdgeInsets.all(8),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: _line),
        boxShadow: const [BoxShadow(color: Color(0x110F2233), blurRadius: 8, offset: Offset(0, 3))],
      ),
      child: Column(
        children: [
          Expanded(
            child: Image.asset(brand[0], fit: BoxFit.contain,
                errorBuilder: (_, __, ___) =>
                    const Icon(Icons.image_not_supported, size: 20, color: _dim)),
          ),
          const SizedBox(height: 6),
          Text(brand[1],
              maxLines: 2,
              textAlign: TextAlign.center,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(
                  fontSize: 9, height: 1.2, color: _navy, fontWeight: FontWeight.w700)),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final items = [...brands, ...brands];
    return SizedBox(
      height: 104,
      child: Listener(
        onPointerDown: (_) => _paused = true,
        onPointerUp: (_) => _paused = false,
        onPointerCancel: (_) => _paused = false,
        child: ListView.separated(
          controller: _controller,
          scrollDirection: Axis.horizontal,
          physics: const BouncingScrollPhysics(),
          itemCount: items.length,
          separatorBuilder: (_, __) => const SizedBox(width: 10),
          itemBuilder: (context, index) => _tile(items[index]),
        ),
      ),
    );
  }
}

class DashboardTab extends StatefulWidget {
  const DashboardTab({super.key, required this.api});
  final Api api;

  @override
  State<DashboardTab> createState() => _DashboardTabState();
}

class _DashboardTabState extends State<DashboardTab> {
  late Future<Map<String, dynamic>> _future;

  @override
  void initState() {
    super.initState();
    _future = widget.api.stats();
  }

  void _reload() => setState(() => _future = widget.api.stats());

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: () async => _reload(),
      child: FutureBuilder<Map<String, dynamic>>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) return const _Loader();
          if (snapshot.hasError) return _ErrorBox('${snapshot.error}', _reload);

          final stats = (snapshot.data?['stats'] ?? {}) as Map<String, dynamic>;
          final plan = (snapshot.data?['plan'] ?? {}) as Map<String, dynamic>;
          final kb = (snapshot.data?['kb'] ?? {}) as Map<String, dynamic>;
          final topics = (snapshot.data?['query_types'] ?? []) as List;

          final cards = <List<String>>[
            ['Inbound calls', '${stats['total'] ?? 0}', '${stats['today'] ?? 0} aaj'],
            ['Answer rate', '${stats['answer_rate'] ?? 0}%', '${stats['answered'] ?? 0} answered'],
            ['Missed', '${stats['missed'] ?? 0}', 'callback chahiye'],
            ['Outbound', '${plan['open'] ?? 0}', 'plan pending'],
            ['KB entries', '${kb['total'] ?? 0}', 'knowledge base'],
            ['Callers', '${stats['callers'] ?? 0}', 'unique numbers'],
          ];

          return ListView(
            padding: const EdgeInsets.all(14),
            children: [
              GridView.count(
                crossAxisCount: 2,
                shrinkWrap: true,
                physics: const NeverScrollableScrollPhysics(),
                mainAxisSpacing: 12,
                crossAxisSpacing: 12,
                childAspectRatio: 1.55,
                children: cards
                    .map((c) => _KpiCard(label: c[0], value: c[1], sub: c[2],
                        accent: c[0] == 'Missed' ? _red : _teal))
                    .toList(),
              ),
              const SizedBox(height: 18),
              const Text('Query topics', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 15)),
              const SizedBox(height: 8),
              if (topics.isEmpty)
                const Text('Abhi call data nahi hai', style: TextStyle(color: Color(0xFFD3E2EE)))
              else
                ...topics.map((row) {
                  final r = row as Map<String, dynamic>;
                  final pct = (r['pct'] ?? 0) as num;
                  return Padding(
                    padding: const EdgeInsets.only(bottom: 9),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(children: [
                          Expanded(child: Text('${r['query_label'] ?? r['query_type']}', style: const TextStyle(fontSize: 13))),
                          Text('${r['n']}', style: const TextStyle(fontSize: 13)),
                        ]),
                        const SizedBox(height: 4),
                        LinearProgressIndicator(
                          value: pct / 100,
                          minHeight: 6,
                          backgroundColor: Color(0x22FFFFFF),
                          valueColor: const AlwaysStoppedAnimation(_amber),
                        ),
                      ],
                    ),
                  );
                }),
              const SizedBox(height: 18),
              const Text('RGT Group brands', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 15)),
              const SizedBox(height: 10),
              const BrandMarquee(),
              const SizedBox(height: 10),
              const Text(
                'RGT Call Manager — RGT Gola Gaddi aur RGT The Smart Choice ki enquiry handle karta hai, '
                'aur RGT Group ke baaki sabhi brands ko bhi serve karta hai.',
                style: TextStyle(fontSize: 11.5, color: Color(0xFFD3E2EE), height: 1.4),
              ),
              const SizedBox(height: 20),
            ],
          );
        },
      ),
    );
  }
}

class _KpiCard extends StatelessWidget {
  const _KpiCard({required this.label, required this.value, required this.sub, required this.accent});
  final String label;
  final String value;
  final String sub;
  final Color accent;

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(
          gradient: const LinearGradient(
            begin: Alignment.topLeft,
            end: Alignment.bottomRight,
            colors: [Color(0xFF16324A), Color(0xFF102636)],
          ),
          borderRadius: BorderRadius.circular(14),
          border: Border.all(color: const Color(0xFFFFB020).withAlpha(110)),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Text(label.toUpperCase(),
                style: const TextStyle(
                    fontSize: 10, color: Color(0xFF8FB9A3), letterSpacing: 0.6,
                    fontWeight: FontWeight.w600)),
            const SizedBox(height: 6),
            Text(value,
                style: const TextStyle(
                    fontSize: 27, fontWeight: FontWeight.w800, color: Color(0xFFFFFFFF))),
            Text(sub, style: const TextStyle(fontSize: 11, color: Color(0xFFC2D3E2))),
          ],
        ),
      );
}

// ---------------------------------------------------------------------- calls
class CallsTab extends StatefulWidget {
  const CallsTab({super.key, required this.api});
  final Api api;

  @override
  State<CallsTab> createState() => _CallsTabState();
}

class _CallsTabState extends State<CallsTab> {
  late Future<List<Map<String, dynamic>>> _future;

  @override
  void initState() {
    super.initState();
    _future = widget.api.calls();
  }

  void _reload() => setState(() => _future = widget.api.calls());

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: () async => _reload(),
      child: FutureBuilder<List<Map<String, dynamic>>>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) return const _Loader();
          if (snapshot.hasError) return _ErrorBox('${snapshot.error}', _reload);
          final rows = snapshot.data ?? [];
          if (rows.isEmpty) {
            return const Center(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(Icons.phone_disabled, size: 42, color: Color(0xFFA9BECF)),
                  SizedBox(height: 10),
                  Text('Abhi koi call record nahi', style: TextStyle(fontSize: 13)),
                  SizedBox(height: 4),
                  Text('Inbound/outbound call aane par yahan dikhegi',
                      style: TextStyle(fontSize: 11, color: Color(0xFFC2D3E2))),
                ],
              ),
            );
          }

          return ListView.separated(
            itemCount: rows.length,
            separatorBuilder: (_, __) => const Divider(height: 1),
            itemBuilder: (context, index) {
              final call = rows[index];
              final outbound = '${call['direction']}' == 'outbound';
              final color = _statusColor('${call['status']}');
              return Card(
                margin: const EdgeInsets.fromLTRB(12, 6, 12, 6),
                child: ListTile(
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                  leading: Container(
                    width: 38,
                    height: 38,
                    decoration: BoxDecoration(
                      color: color.withAlpha(28),
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: Icon(
                      outbound ? Icons.call_made : Icons.call_received,
                      color: color,
                      size: 20,
                    ),
                  ),
                  title: Row(
                    children: [
                      Expanded(
                        child: Text(
                          '${outbound ? call['to'] : call['from']}',
                          style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600),
                        ),
                      ),
                      _pill('${call['status']}', color),
                    ],
                  ),
                  subtitle: Padding(
                    padding: const EdgeInsets.only(top: 3),
                    child: Text(
                      '${outbound ? 'Outbound' : 'Inbound'} · ${call['query_label']} · '
                      '${call['duration']}s\n${call['started_ist']}',
                      style: const TextStyle(fontSize: 11.5, height: 1.35),
                    ),
                  ),
                  trailing: const Icon(Icons.chevron_right, size: 18),
                  onTap: () => Navigator.push(
                    context,
                    MaterialPageRoute(
                      builder: (_) => CallDetailPage(api: widget.api, callId: call['id'] as int),
                    ),
                  ),
                ),
              );
            },
          );
        },
      ),
    );
  }
}

// ------------------------------------------------------------------ enquiries
class EnquiriesTab extends StatefulWidget {
  const EnquiriesTab({super.key, required this.api});
  final Api api;

  @override
  State<EnquiriesTab> createState() => _EnquiriesTabState();
}

class _EnquiriesTabState extends State<EnquiriesTab> {
  late Future<List<Map<String, dynamic>>> _future;

  @override
  void initState() {
    super.initState();
    _future = widget.api.enquiries();
  }

  void _reload() => setState(() => _future = widget.api.enquiries());

  Future<void> _answer(Map<String, dynamic> item) async {
    final controller = TextEditingController(text: '${item['answer'] ?? ''}');
    final answer = await showDialog<String>(
      context: context,
      builder: (_) => AlertDialog(
        title: const Text('Jawab likhein'),
        content: TextField(
          controller: controller,
          maxLines: 4,
          decoration: const InputDecoration(hintText: 'Admin se confirm karke jawab likhein'),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(context, controller.text.trim()),
              child: const Text('Save')),
        ],
      ),
    );
    if (answer == null || answer.isEmpty) return;
    try {
      await widget.api.answerEnquiry(item['id'] as int, answer);
      _reload();
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Jawab save — KB aur outbound call me juda')));
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Save fail: $e')));
    }
  }

  Future<void> _detail(int id) async {
    showModalBottomSheet(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (_) => FutureBuilder<Map<String, dynamic>>(
        future: widget.api.enquiryDetail(id),
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) {
            return const SizedBox(height: 200, child: _Loader());
          }
          if (snapshot.hasError) {
            return Padding(
              padding: const EdgeInsets.all(24),
              child: Text('${snapshot.error}'),
            );
          }
          final data = snapshot.data ?? {};
          final enquiry = (data['enquiry'] ?? {}) as Map<String, dynamic>;
          final customer = (data['customer'] ?? {}) as Map<String, dynamic>;
          final calls = (data['calls'] ?? []) as List;

          return DraggableScrollableSheet(
            expand: false,
            initialChildSize: 0.7,
            builder: (context, controller) => ListView(
              controller: controller,
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 24),
              children: [
                Text('${enquiry['name'] ?? enquiry['phone']}',
                    style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
                const SizedBox(height: 4),
                Text('${enquiry['phone']} · ${enquiry['source']} · ${enquiry['created_ist']}',
                    style: const TextStyle(fontSize: 12, color: Color(0xFFD3E2EE))),
                const Divider(height: 24),
                Text('Query: ${enquiry['query'] ?? '—'}'),
                const SizedBox(height: 8),
                Text('Topic: ${enquiry['query_label']}'),
                Text('Status: ${enquiry['status']}'),
                const SizedBox(height: 8),
                Text('Jawab: ${enquiry['answer'] ?? '—'}'),
                if ('${enquiry['answer_source'] ?? ''}'.isNotEmpty)
                  Text('Source: ${enquiry['answer_source']}', style: const TextStyle(fontSize: 12, color: Color(0xFFD3E2EE))),
                const Divider(height: 24),
                Text('Customer: ${customer['name'] ?? '—'} · calls ${customer['call_count'] ?? 0} · balance ₹${customer['outstanding'] ?? 0}'),
                const Divider(height: 24),
                const Text('Purani calls', style: TextStyle(fontWeight: FontWeight.w700)),
                ...calls.map((c) {
                  final row = c as Map<String, dynamic>;
                  return ListTile(
                    dense: true,
                    contentPadding: EdgeInsets.zero,
                    title: Text('${row['started_at']} · ${row['query_type']}'),
                    subtitle: Text('${row['status']} · ${row['duration']}s'),
                  );
                }),
              ],
            ),
          );
        },
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: () async => _reload(),
      child: FutureBuilder<List<Map<String, dynamic>>>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) return const _Loader();
          if (snapshot.hasError) return _ErrorBox('${snapshot.error}', _reload);
          final rows = snapshot.data ?? [];
          if (rows.isEmpty) return const Center(child: Text('Koi enquiry nahi'));

          return ListView.builder(
            padding: const EdgeInsets.all(12),
            itemCount: rows.length,
            itemBuilder: (context, index) {
              final item = rows[index];
              final open = item['status'] == 'open';
              return Card(
                margin: const EdgeInsets.only(bottom: 10),
                child: ListTile(
                  leading: Icon(open ? Icons.mark_email_unread : Icons.check_circle,
                      color: open ? _amber : _green),
                  title: Text('${item['name'] ?? item['phone']}'),
                  subtitle: Text('${item['query'] ?? ''}\n${item['query_label']} · ${item['created_ist']}',
                      maxLines: 3, style: const TextStyle(fontSize: 12)),
                  isThreeLine: true,
                  trailing: open
                      ? FilledButton(onPressed: () => _answer(item), child: const Text('Jawab'))
                      : _pill('answered', _green),
                  onTap: () => _detail(item['id'] as int),
                ),
              );
            },
          );
        },
      ),
    );
  }
}

// ----------------------------------------------------------------------- plan
class PlanTab extends StatefulWidget {
  const PlanTab({super.key, required this.api});
  final Api api;

  @override
  State<PlanTab> createState() => _PlanTabState();
}

class _PlanTabState extends State<PlanTab> {
  late Future<List<Map<String, dynamic>>> _future;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _future = widget.api.plan();
  }

  void _reload() => setState(() => _future = widget.api.plan());

  Future<void> _generate() async {
    setState(() => _busy = true);
    try {
      final result = await widget.api.generatePlan();
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text('Plan ready: ${result['created'] ?? 0} items bane')));
      _reload();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Fail: $e')));
    }
    if (mounted) setState(() => _busy = false);
  }

  Future<void> _changeStatus(int id, String status) async {
    try {
      await widget.api.setPlanStatus(id, status);
      _reload();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Update fail: $e')));
    }
  }

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 12, 12, 4),
          child: Row(
            children: [
              Expanded(
                child: FilledButton.icon(
                  onPressed: _busy ? null : _generate,
                  icon: const Icon(Icons.auto_awesome, size: 18),
                  label: Text(_busy ? 'Bana rahe hain…' : 'Plan generate karein'),
                ),
              ),
              const SizedBox(width: 8),
              IconButton(onPressed: _reload, icon: const Icon(Icons.refresh)),
            ],
          ),
        ),
        Expanded(
          child: FutureBuilder<List<Map<String, dynamic>>>(
            future: _future,
            builder: (context, snapshot) {
              if (snapshot.connectionState == ConnectionState.waiting) return const _Loader();
              if (snapshot.hasError) return _ErrorBox('${snapshot.error}', _reload);
              final rows = snapshot.data ?? [];
              if (rows.isEmpty) {
                return const Center(child: Text('Plan khaali hai — upar se generate karein'));
              }
              return ListView.builder(
                padding: const EdgeInsets.all(12),
                itemCount: rows.length,
                itemBuilder: (context, index) {
                  final item = rows[index];
                  final id = item['id'] as int;
                  return Card(
                    margin: const EdgeInsets.only(bottom: 10),
                    child: ExpansionTile(
                      leading: CircleAvatar(
                        backgroundColor: _amber.withAlpha(30),
                        child: Text('${item['priority']}',
                            style: const TextStyle(fontSize: 11, color: _amber)),
                      ),
                      title: Text('${item['name'] ?? item['phone']}'),
                      subtitle: Text('${item['phone']} · ${item['query_label']} · ${item['status_label']}',
                          style: const TextStyle(fontSize: 11.5)),
                      childrenPadding: const EdgeInsets.fromLTRB(16, 0, 16, 14),
                      children: [
                        Align(
                          alignment: Alignment.centerLeft,
                          child: Text('Jawab: ${item['answer'] ?? '—'}',
                              style: const TextStyle(fontSize: 12.5)),
                        ),
                        const SizedBox(height: 8),
                        Align(
                          alignment: Alignment.centerLeft,
                          child: Text('Script:\n${item['script'] ?? ''}',
                              style: const TextStyle(fontSize: 11.5, height: 1.35)),
                        ),
                        const SizedBox(height: 10),
                        Wrap(spacing: 6, runSpacing: 6, children: [
                          ActionChip(label: const Text('Called'), onPressed: () => _changeStatus(id, 'called')),
                          ActionChip(label: const Text('Answered'), onPressed: () => _changeStatus(id, 'answered')),
                          ActionChip(label: const Text('Converted'), onPressed: () => _changeStatus(id, 'converted')),
                          ActionChip(label: const Text('Not interested'), onPressed: () => _changeStatus(id, 'not_interested')),
                        ]),
                      ],
                    ),
                  );
                },
              );
            },
          ),
        ),
      ],
    );
  }
}

// ----------------------------------------------------------------------- more
class MoreTab extends StatelessWidget {
  const MoreTab({super.key, required this.api, required this.role, required this.username});
  final Api api;
  final String role;
  final String username;

  @override
  Widget build(BuildContext context) {
    final isAdmin = role == 'admin';
    return ListView(
      padding: const EdgeInsets.all(14),
      children: [
        Card(
          child: ListTile(
            leading: const CircleAvatar(backgroundColor: _navy, child: Icon(Icons.person, color: Color(0xFFFFFFFF))),
            title: Text(username.isEmpty ? '—' : username),
            subtitle: Text(isAdmin ? 'Admin' : 'Executive'),
          ),
        ),
        const SizedBox(height: 8),
        _tile(context, Icons.menu_book, 'Knowledge Base', 'Jawab add / update / upload karein',
            () => Navigator.push(context, MaterialPageRoute(builder: (_) => KbPage(api: api)))),
        _tile(context, Icons.school, 'KB training (drafts)', 'PDF / text / recording se naye jawab',
            () => Navigator.push(context, MaterialPageRoute(builder: (_) => KbTrainPage(api: api)))),
        _tile(context, Icons.mic, 'Call audio upload', 'Recording se transcript + suggestion',
            () => Navigator.push(context, MaterialPageRoute(builder: (_) => AudioPage(api: api)))),
        _tile(context, Icons.people, 'Team (admin + executive)', isAdmin ? 'User add / password badlein' : 'Sirf admin',
            () => Navigator.push(context, MaterialPageRoute(builder: (_) => UsersPage(api: api, isAdmin: isAdmin)))),
        _tile(context, Icons.hub, 'App guide', 'App kaise kaam karta hai — poora flow',
            () => Navigator.push(context, MaterialPageRoute(builder: (_) => const AppGuidePage()))),
        _tile(context, Icons.checklist, 'Kaam karne ka tarika', 'Instructions',
            () => Navigator.push(context, MaterialPageRoute(builder: (_) => InfoPage(api: api, showInstructions: true)))),
        _tile(context, Icons.info_outline, 'App ke baare me', 'RGT Group',
            () => Navigator.push(context, MaterialPageRoute(builder: (_) => InfoPage(api: api, showInstructions: false)))),
        if (isAdmin)
          _tile(context, Icons.delete_forever, 'Data reset (demo hataayein)', 'Sirf admin — pakka karne par',
              () => Navigator.push(context, MaterialPageRoute(builder: (_) => ResetPage(api: api))),
              danger: true),
      ],
    );
  }

  Widget _tile(BuildContext context, IconData icon, String title, String sub,
      VoidCallback onTap, {bool danger = false}) {
    return Card(
      child: ListTile(
        leading: Icon(icon, color: danger ? _red : _teal, size: 22),
        title: Text(title, style: TextStyle(color: danger ? _red : null)),
        subtitle: Text(sub, style: const TextStyle(fontSize: 11.5)),
        trailing: const Icon(Icons.chevron_right),
        onTap: onTap,
      ),
    );
  }
}

// ------------------------------------------------------------------ KB page
class KbPage extends StatefulWidget {
  const KbPage({super.key, required this.api});
  final Api api;

  @override
  State<KbPage> createState() => _KbPageState();
}

class _KbPageState extends State<KbPage> {
  late Future<List<Map<String, dynamic>>> _future;
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _future = widget.api.kbEntries();
  }

  void _reload() => setState(() => _future = widget.api.kbEntries());

  Future<void> _add() async {
    final q = TextEditingController();
    final a = TextEditingController();
    final t = TextEditingController();
    String category = 'general';
    final saved = await showDialog<bool>(
      context: context,
      builder: (_) => StatefulBuilder(
        builder: (context, setLocal) => AlertDialog(
          title: const Text('Naya KB entry'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                TextField(controller: q, decoration: const InputDecoration(labelText: 'Question')),
                TextField(controller: a, maxLines: 3, decoration: const InputDecoration(labelText: 'Answer')),
                const SizedBox(height: 8),
                DropdownButtonFormField<String>(
                  initialValue: category,
                  decoration: const InputDecoration(labelText: 'Category'),
                  items: const [
                    'general', 'price', 'availability', 'location',
                    'documents', 'payment', 'booking', 'complaint',
                  ].map((c) => DropdownMenuItem(value: c, child: Text(c))).toList(),
                  onChanged: (v) => setLocal(() => category = v ?? 'general'),
                ),
                TextField(controller: t, decoration: const InputDecoration(labelText: 'Tags')),
              ],
            ),
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Save')),
          ],
        ),
      ),
    );
    if (saved != true) return;
    try {
      await widget.api.addKb(q.text.trim(), a.text.trim(), category, t.text.trim());
      _reload();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Fail: $e')));
    }
  }

  Future<void> _upload() async {
    setState(() => _busy = true);
    try {
      final path = await widget.api.pickFile('*/*');
      if (path == null) {
        if (mounted) setState(() => _busy = false);
        return;
      }
      final res = await widget.api.uploadKb(path, 'admin_app');
      final report = (res['report'] ?? {}) as Map<String, dynamic>;
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text('Import: ${report['kb_added'] ?? 0} entries, ${report['rows'] ?? 0} rows')));
      _reload();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Upload fail: $e')));
    }
    if (mounted) setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Knowledge Base'),
        actions: [
          IconButton(onPressed: _busy ? null : _upload, icon: const Icon(Icons.upload_file), tooltip: 'CSV/XLSX upload'),
        ],
      ),
      floatingActionButton: FloatingActionButton(onPressed: _add, child: const Icon(Icons.add)),
      body: FutureBuilder<List<Map<String, dynamic>>>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) return const _Loader();
          if (snapshot.hasError) return _ErrorBox('${snapshot.error}', _reload);
          final rows = snapshot.data ?? [];
          if (rows.isEmpty) return const Center(child: Text('KB khaali hai — + se add karein'));

          return ListView.separated(
            itemCount: rows.length,
            separatorBuilder: (_, __) => const Divider(height: 1),
            itemBuilder: (context, index) {
              final entry = rows[index];
              return ListTile(
                title: Text('${entry['question'] ?? ''}', style: const TextStyle(fontSize: 13.5)),
                subtitle: Text('${entry['answer'] ?? ''}',
                    maxLines: 2, overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontSize: 11.5)),
                trailing: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    _pill('${entry['category'] ?? ''}', _teal),
                    IconButton(
                      icon: const Icon(Icons.delete_outline, size: 20, color: _red),
                      onPressed: () async {
                        final ok = await showDialog<bool>(
                          context: context,
                          builder: (_) => AlertDialog(
                            title: const Text('Delete karein?'),
                            content: Text('${entry['question'] ?? ''}'),
                            actions: [
                              TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Nahi')),
                              FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Delete')),
                            ],
                          ),
                        );
                        if (ok != true) return;
                        try {
                          await widget.api.deleteKb(entry['id'] as int);
                          _reload();
                        } catch (e) {
                          if (!mounted) return;
                          ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Fail: $e')));
                        }
                      },
                    ),
                  ],
                ),
              );
            },
          );
        },
      ),
    );
  }
}

// ---------------------------------------------------------------- users page
class UsersPage extends StatefulWidget {
  const UsersPage({super.key, required this.api, required this.isAdmin});
  final Api api;
  final bool isAdmin;

  @override
  State<UsersPage> createState() => _UsersPageState();
}

class _UsersPageState extends State<UsersPage> {
  late Future<List<Map<String, dynamic>>> _future;

  @override
  void initState() {
    super.initState();
    _future = widget.api.users();
  }

  void _reload() => setState(() => _future = widget.api.users());

  Future<void> _create() async {
    final u = TextEditingController();
    final p = TextEditingController();
    String role = 'executive';
    final ok = await showDialog<bool>(
      context: context,
      builder: (_) => StatefulBuilder(
        builder: (context, setLocal) => AlertDialog(
          title: const Text('Naya user'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(controller: u, decoration: const InputDecoration(labelText: 'Username')),
              TextField(controller: p, decoration: const InputDecoration(labelText: 'Password (6+)')),
              const SizedBox(height: 8),
              DropdownButtonFormField<String>(
                initialValue: role,
                decoration: const InputDecoration(labelText: 'Role'),
                items: const ['executive', 'admin']
                    .map((r) => DropdownMenuItem(value: r, child: Text(r)))
                    .toList(),
                onChanged: (v) => setLocal(() => role = v ?? 'executive'),
              ),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Add')),
          ],
        ),
      ),
    );
    if (ok != true) return;
    try {
      await widget.api.createUser(u.text.trim(), p.text, role);
      _reload();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Fail: $e')));
    }
  }

  Future<void> _edit(Map<String, dynamic> user) async {
    final p = TextEditingController();
    String role = '${user['role'] ?? 'executive'}';
    final ok = await showDialog<bool>(
      context: context,
      builder: (_) => StatefulBuilder(
        builder: (context, setLocal) => AlertDialog(
          title: Text('${user['username']}'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(controller: p, decoration: const InputDecoration(labelText: 'Naya password (khaali = na badlein)')),
              const SizedBox(height: 8),
              DropdownButtonFormField<String>(
                initialValue: role,
                decoration: const InputDecoration(labelText: 'Role'),
                items: const ['executive', 'admin']
                    .map((r) => DropdownMenuItem(value: r, child: Text(r)))
                    .toList(),
                onChanged: (v) => setLocal(() => role = v ?? 'executive'),
              ),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Save')),
          ],
        ),
      ),
    );
    if (ok != true) return;
    try {
      await widget.api.updateUser(user['id'] as int, password: p.text, role: role);
      _reload();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Fail: $e')));
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Team')),
      floatingActionButton: widget.isAdmin
          ? FloatingActionButton(onPressed: _create, child: const Icon(Icons.person_add))
          : null,
      body: FutureBuilder<List<Map<String, dynamic>>>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) return const _Loader();
          if (snapshot.hasError) return _ErrorBox('${snapshot.error}', _reload);
          final rows = snapshot.data ?? [];
          return ListView.separated(
            itemCount: rows.length,
            separatorBuilder: (_, __) => const Divider(height: 1),
            itemBuilder: (context, index) {
              final user = rows[index];
              final builtin = user['builtin'] == true;
              return ListTile(
                leading: CircleAvatar(
                  backgroundColor: '${user['role']}' == 'admin' ? _navy : _teal,
                  child: Icon('${user['role']}' == 'admin' ? Icons.shield : Icons.person,
                      size: 18, color: Color(0xFFFFFFFF)),
                ),
                title: Text('${user['username']}'),
                subtitle: Text('${user['role']}'),
                trailing: builtin || !widget.isAdmin
                    ? null
                    : Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          IconButton(icon: const Icon(Icons.edit, size: 20), onPressed: () => _edit(user)),
                          IconButton(
                            icon: const Icon(Icons.delete_outline, size: 20, color: _red),
                            onPressed: () async {
                              try {
                                await widget.api.deleteUser(user['id'] as int);
                                _reload();
                              } catch (e) {
                                if (!mounted) return;
                                ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Fail: $e')));
                              }
                            },
                          ),
                        ],
                      ),
              );
            },
          );
        },
      ),
    );
  }
}

// ----------------------------------------------------------------- info page
class InfoPage extends StatefulWidget {
  const InfoPage({super.key, required this.api, required this.showInstructions});
  final Api api;
  final bool showInstructions;

  @override
  State<InfoPage> createState() => _InfoPageState();
}

class _InfoPageState extends State<InfoPage> {
  late Future<Map<String, dynamic>> _future;

  @override
  void initState() {
    super.initState();
    _future = widget.api.info();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text(widget.showInstructions ? 'Kaam karne ka tarika' : 'App ke baare me')),
      body: FutureBuilder<Map<String, dynamic>>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) return const _Loader();
          if (snapshot.hasError) {
            return _ErrorBox('${snapshot.error}',
                () => setState(() => _future = widget.api.info()));
          }
          final data = snapshot.data ?? {};
          if (widget.showInstructions) {
            final items = (data['instructions'] ?? []) as List;
            return ListView.separated(
              padding: const EdgeInsets.all(14),
              itemCount: items.length,
              separatorBuilder: (_, __) => const Divider(height: 1),
              itemBuilder: (context, index) => ListTile(
                leading: CircleAvatar(
                  backgroundColor: _amber.withAlpha(30),
                  child: Text('${index + 1}', style: const TextStyle(fontSize: 12, color: _amber)),
                ),
                title: Text('${items[index]}', style: const TextStyle(fontSize: 13, height: 1.4)),
              ),
            );
          }
          final about = (data['about'] ?? {}) as Map<String, dynamic>;
          return ListView(
            padding: const EdgeInsets.all(16),
            children: [
              Center(
                child: ClipRRect(
                  borderRadius: BorderRadius.circular(16),
                  child: Image.asset('assets/app_logo.png', width: 100, height: 100),
                ),
              ),
              const SizedBox(height: 14),
              Text('${about['app'] ?? 'RGT Call Manager'}',
                  textAlign: TextAlign.center,
                  style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w800)),
              const SizedBox(height: 4),
              Text('${about['subtitle'] ?? ''}',
                  textAlign: TextAlign.center,
                  style: const TextStyle(fontSize: 12, color: Color(0xFFD3E2EE))),
              const Divider(height: 30),
              Text('${about['handles'] ?? ''}', style: const TextStyle(fontSize: 13, height: 1.5)),
              const SizedBox(height: 12),
              Text('Enquiry number: ${about['enquiry_number'] ?? ''}'),
              Text('Voice agent: ${about['voice_agent'] ?? ''}'),
              const SizedBox(height: 18),
              const Text('Brands served', style: TextStyle(fontWeight: FontWeight.w700)),
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: brands
                    .map((b) => Chip(
                          avatar: ClipOval(child: Image.asset(b[0], width: 20, height: 20,
                              errorBuilder: (_, __, ___) => const Icon(Icons.business, size: 16))),
                          label: Text(b[1], style: const TextStyle(fontSize: 10.5)),
                        ))
                    .toList(),
              ),
            ],
          );
        },
      ),
    );
  }
}

// ---------------------------------------------------------------- audio page
class AudioPage extends StatefulWidget {
  const AudioPage({super.key, required this.api});
  final Api api;

  @override
  State<AudioPage> createState() => _AudioPageState();
}

class _AudioPageState extends State<AudioPage> {
  final _phone = TextEditingController();
  String? _path;
  String? _name;
  bool _busy = false;
  Map<String, dynamic>? _result;

  Future<void> _pick() async {
    try {
      final path = await widget.api.pickFile('audio/*');
      if (path == null) return;
      if (!mounted) return;
      setState(() {
        _path = path;
        _name = path.split('/').last;
      });
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e')));
    }
  }

  Future<void> _upload() async {
    if (_path == null) return;
    setState(() => _busy = true);
    try {
      final res = await widget.api.uploadAudio(_path!, _phone.text.trim());
      if (!mounted) return;
      setState(() => _result = res);
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Upload fail: $e')));
    }
    if (mounted) setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Call audio upload')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          const Text(
            'Caller ki call ki recording upload karein — app transcript nikaal kar topic pehchanega, '
            'KB se jawab dhoondhega, aur jawab na mile to open query bana dega. Isse app apne aap behtar hota hai.',
            style: TextStyle(fontSize: 12.5, height: 1.5, color: Color(0xFFD3E2EE)),
          ),
          const SizedBox(height: 16),
          OutlinedButton.icon(
            onPressed: _pick,
            icon: const Icon(Icons.audio_file),
            label: Text(_name ?? 'Audio file chunein (mp3/wav/m4a)'),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _phone,
            keyboardType: TextInputType.phone,
            decoration: const InputDecoration(labelText: 'Caller ka number (optional)'),
          ),
          const SizedBox(height: 16),
          FilledButton(
            onPressed: _busy || _path == null ? null : _upload,
            child: Text(_busy ? 'Upload ho raha hai…' : 'Upload karein'),
          ),
          if (_result != null) ...[
            const Divider(height: 30),
            Text('Status: ${_result!['note']?.toString().isNotEmpty == true ? _result!['note'] : 'OK'}'),
            if ('${_result!['query_label'] ?? ''}'.isNotEmpty)
              Text('Topic: ${_result!['query_label']}'),
            if ('${_result!['matched_answer'] ?? ''}'.isNotEmpty)
              Text('KB jawab: ${_result!['matched_answer']}'),
            if ('${_result!['suggestion'] ?? ''}'.isNotEmpty)
              Text('Suggestion: ${_result!['suggestion']}'),
            if ('${_result!['transcript'] ?? ''}'.isNotEmpty) ...[
              const SizedBox(height: 10),
              const Text('Transcript', style: TextStyle(fontWeight: FontWeight.w700)),
              Text('${_result!['transcript']}', style: const TextStyle(fontSize: 12, height: 1.4)),
            ],
          ],
        ],
      ),
    );
  }
}

// ---------------------------------------------------------------- reset page
class ResetPage extends StatelessWidget {
  const ResetPage({super.key, required this.api});
  final Api api;

  Future<void> _reset(BuildContext context) async {
    final controller = TextEditingController();
    final ok = await showDialog<bool>(
      context: context,
      builder: (_) => AlertDialog(
        title: const Text('Poora data reset?'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Text(
              'Server se saara call, enquiry, plan aur customer data delete ho jayega. '
              'Knowledge base aur users bache rahenge. Yeh wapas nahi aayega.',
              style: TextStyle(fontSize: 12.5, height: 1.4),
            ),
            const SizedBox(height: 12),
            TextField(controller: controller, decoration: const InputDecoration(labelText: 'RESET likhein')),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
          FilledButton(
            onPressed: () => Navigator.pop(context, controller.text.trim().toUpperCase() == 'RESET'),
            child: const Text('Reset'),
          ),
        ],
      ),
    );
    if (ok != true) return;
    try {
      final res = await api.resetData();
      if (!context.mounted) return;
      final deleted = (res['deleted'] ?? {}) as Map<String, dynamic>;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
          content: Text('Reset ho gaya — ${deleted['calls'] ?? 0} calls, '
              '${deleted['enquiries'] ?? 0} enquiries hataye')));
    } catch (e) {
      if (!context.mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Reset fail: $e')));
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Data reset')),
      body: Padding(
        padding: const EdgeInsets.all(18),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const Icon(Icons.warning_amber_rounded, size: 56, color: _red),
            const SizedBox(height: 14),
            const Text('Sirf admin ke liye', textAlign: TextAlign.center,
                style: TextStyle(fontWeight: FontWeight.w700)),
            const SizedBox(height: 10),
            const Text(
              'Yeh demo/transactional data server se delete karta hai taaki app live ho sake. '
              'Knowledge base, users aur settings safe rahenge.',
              textAlign: TextAlign.center,
              style: TextStyle(fontSize: 12.5, height: 1.5, color: Color(0xFFD3E2EE)),
            ),
            const SizedBox(height: 24),
            FilledButton(
              style: FilledButton.styleFrom(backgroundColor: _red),
              onPressed: () => _reset(context),
              child: const Text('Data reset karein'),
            ),
          ],
        ),
      ),
    );
  }
}

// ------------------------------------------------------------------- MCP tab
class McpTab extends StatefulWidget {
  const McpTab({super.key, required this.api});
  final Api api;

  @override
  State<McpTab> createState() => _McpTabState();
}

class _McpTabState extends State<McpTab> {
  bool _busy = true;
  Map<String, dynamic> _status = {};
  List<dynamic> _plan = [];
  List<dynamic> _calls = [];
  List<dynamic> _live = [];
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final status = await widget.api.mcpStatus();
      final plan = await widget.api.mcpPlan();
      final calls = await widget.api.mcpCalls();
      List<dynamic> live = [];
      try {
        live = await widget.api.liveCalls();
      } catch (_) {
        live = [];
      }
      if (!mounted) return;
      setState(() {
        _status = status;
        _plan = plan;
        _calls = calls;
        _live = live;
      });
    } catch (e) {
      if (mounted) setState(() => _error = '$e');
    }
    if (mounted) setState(() => _busy = false);
  }

  Future<void> _planAi() async {
    setState(() => _busy = true);
    try {
      final res = await widget.api.planAi();
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: Text('Plan AI: ${res['created'] ?? 0} naye, ${res['updated'] ?? 0} update, '
            'MCP ${res['mcp_used'] ?? 0}'),
      ));
      await _load();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Plan AI fail: $e')));
      setState(() => _busy = false);
    }
  }

  void _showInstruction(dynamic item) {
    final text = '${item['answer_text'] ?? ''}'.trim();
    showDialog<void>(
      context: context,
      builder: (_) => AlertDialog(
        title: Text('${item['name'] ?? item['phone'] ?? 'Instruction'}'),
        content: SingleChildScrollView(
          child: Text(text.isEmpty ? 'Is item par instruction nahi hai — Plan AI chalayein.' : text,
              style: const TextStyle(fontSize: 13, height: 1.4)),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: const Text('Band')),
        ],
      ),
    );
  }

  Future<void> _call(dynamic item) async {
    final controller = TextEditingController();
    final instruction = await showDialog<String>(
      context: context,
      builder: (_) => AlertDialog(
        title: const Text('Call + instruction'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text('${item['name'] ?? ''} · ${item['phone'] ?? ''}',
                style: const TextStyle(fontSize: 12)),
            const SizedBox(height: 10),
            TextField(
              controller: controller,
              maxLines: 4,
              decoration: const InputDecoration(
                labelText: 'Within-call instruction',
                hintText: 'jaise: rate poochho, deposit ka option batao',
                border: OutlineInputBorder(),
              ),
            ),
            const SizedBox(height: 8),
            Align(
              alignment: Alignment.centerLeft,
              child: TextButton.icon(
                onPressed: () async {
                  try {
                    final res = await widget.api.mcpPrompt(
                      itemId: item['id'] is int
                          ? item['id'] as int
                          : int.tryParse('${item['id']}'),
                    );
                    controller.text = '${res['prompt'] ?? ''}';
                    controller.selection =
                        TextSelection.collapsed(offset: controller.text.length);
                  } catch (e) {
                    ScaffoldMessenger.of(context).showSnackBar(
                        SnackBar(content: Text('Prompt fail: $e')));
                  }
                },
                icon: const Icon(Icons.auto_fix_high, size: 16),
                label: const Text('Prompt banao (AI)'),
              ),
            ),
            const SizedBox(height: 6),
            Wrap(
              spacing: 6,
              runSpacing: 6,
              children: [
                for (final t in const [
                  'Aaj ka rate batao',
                  'Payment kab milega',
                  'Deposit sale samjhao',
                  'Site visit fix karo',
                ])
                  ActionChip(
                    label: Text(t, style: const TextStyle(fontSize: 11)),
                    onPressed: () {
                      final text = controller.text.trim();
                      controller.text = text.isEmpty ? t : '$text\n$t';
                      controller.selection =
                          TextSelection.collapsed(offset: controller.text.length);
                    },
                  ),
              ],
            ),
          ],
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
          FilledButton(
            onPressed: () => Navigator.pop(context, controller.text),
            child: const Text('Call karo'),
          ),
        ],
      ),
    );
    if (instruction == null) return;
    final trimmed = instruction.trim();
    if (trimmed.isEmpty) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
          content: Text('Pehle prompt banayein — bina prompt ke call nahi jayegi')));
      return;
    }
    try {
      final awake = await widget.api.warmUp();
      if (!awake) {
        if (!mounted) return;
        ScaffoldMessenger.of(context).showSnackBar(const SnackBar(
            content: Text('Server jaag nahi paya — thodi der baad try karein')));
        return;
      }
      final res = await widget.api.mcpOutbound(
        itemId: item['id'] is int ? item['id'] : int.tryParse('${item['id']}'),
        instruction: trimmed,
      );
      if (!mounted) return;
      final dry = res['dry_run'] == true;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: Text(dry
            ? 'Dry run: payload ready (${res['payload']?['caller_id'] ?? ''}). SAMVAAD_DRY_RUN=false karke live jayegi.'
            : 'Call shuru: ${res['call_uuid'] ?? res['call_id'] ?? ''}'),
      ));
      _load();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Call fail: $e')));
    }
  }

  Widget _chip(String label, bool ok, String detail) {
    final color = ok ? const Color(0xFF1F8A55) : const Color(0xFFC0392B);
    return Container(
      margin: const EdgeInsets.only(right: 8),
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
        color: color.withAlpha(20),
        borderRadius: BorderRadius.circular(999),
        border: Border.all(color: color.withAlpha(90)),
      ),
      child: Row(mainAxisSize: MainAxisSize.min, children: [
        Container(width: 8, height: 8, decoration: BoxDecoration(color: color, shape: BoxShape.circle)),
        const SizedBox(width: 6),
        Text('$label ${detail.isEmpty ? '' : detail}',
            style: TextStyle(fontSize: 11, color: color)),
      ]),
    );
  }

  @override
  Widget build(BuildContext context) {
    final samvaad = (_status['samvaad'] ?? {}) as Map<String, dynamic>;
    final mcp = (_status['mcp'] ?? {}) as Map<String, dynamic>;
    final db = (_status['database'] ?? {}) as Map<String, dynamic>;

    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        padding: const EdgeInsets.all(14),
        children: [
          Wrap(children: [
            _chip('Samvaad', samvaad['reachable'] == true, '${samvaad['agents'] ?? 0} agent'),
            _chip('rgt-mcp', mcp['reachable'] == true, ''),
            _chip('DB', db['ok'] == true, '${db['calls'] ?? 0} calls'),
          ]),
          const SizedBox(height: 6),
          Text('Display ID: ${_status['caller_id'] ?? '—'}${_status['dry_run'] == true ? ' · dry run' : ''}',
              style: const TextStyle(fontSize: 11, color: Color(0xFFD3E2EE))),
          if (_error != null) ...[
            const SizedBox(height: 8),
            Text('Error: $_error', style: const TextStyle(color: Color(0xFFC0392B), fontSize: 12)),
          ],
          const SizedBox(height: 10),
          Row(children: [
            Expanded(
              child: FilledButton.icon(
                onPressed: _busy ? null : _planAi,
                icon: const Icon(Icons.auto_awesome, size: 18),
                label: const Text('Plan AI'),
              ),
            ),
            const SizedBox(width: 8),
            IconButton(onPressed: _busy ? null : _load, icon: const Icon(Icons.refresh)),
          ]),
          if (_live.isNotEmpty) ...[
            const SizedBox(height: 10),
            Row(children: [
              const Icon(Icons.graphic_eq, size: 16, color: _green),
              const SizedBox(width: 6),
              Expanded(
                child: Text('Live calls (${_live.length})',
                    style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 13)),
              ),
              TextButton(onPressed: _busy ? null : _load, child: const Text('Refresh')),
            ]),
            ..._live.take(5).map((c) {
              final tail = (c['transcript_tail'] as List?)?.join('\n') ?? '';
              final instruction = '${c['instruction'] ?? ''}'.trim();
              return Card(
                margin: const EdgeInsets.only(bottom: 8),
                child: Padding(
                  padding: const EdgeInsets.all(10),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(children: [
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 2),
                          decoration: BoxDecoration(
                            color: c['direction'] == 'outbound'
                                ? _amber.withAlpha(30)
                                : _green.withAlpha(30),
                            borderRadius: BorderRadius.circular(8),
                          ),
                          child: Text('${c['direction']}',
                              style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w700)),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text('${c['from'] ?? ''} → ${c['to'] ?? ''}',
                              style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600)),
                        ),
                        Text('${c['status'] ?? ''}',
                            style: const TextStyle(fontSize: 10, color: _dim)),
                      ]),
                      const SizedBox(height: 6),
                      Container(
                        width: double.infinity,
                        padding: const EdgeInsets.all(8),
                        decoration: BoxDecoration(
                          color: const Color(0xFFF7FAFD),
                          borderRadius: BorderRadius.circular(8),
                          border: Border.all(color: _line),
                        ),
                        child: Text(
                          tail.isEmpty ? 'Abhi transcript nahi aaya…' : tail,
                          style: const TextStyle(fontSize: 10.5, height: 1.35),
                          maxLines: 6,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                      const SizedBox(height: 6),
                      Text(instruction.isEmpty ? 'Koi live instruction nahi' : 'Instruction: $instruction',
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(fontSize: 10.5, color: _dim)),
                      const SizedBox(height: 6),
                      Row(children: [
                        Expanded(
                          child: OutlinedButton(
                            onPressed: () => _liveInstruction(c, suggest: true),
                            child: const Text('AI suggestion', style: TextStyle(fontSize: 11)),
                          ),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: FilledButton(
                            onPressed: () => _liveInstruction(c),
                            child: const Text('Instruction', style: TextStyle(fontSize: 11)),
                          ),
                        ),
                      ]),
                    ],
                  ),
                ),
              );
            }),
          ],
          const SizedBox(height: 10),
          Row(children: [
            const Expanded(child: Text('Outbound plan', style: TextStyle(fontWeight: FontWeight.w700))),
            Text('${_plan.length}', style: const TextStyle(fontSize: 12)),
          ]),
          const SizedBox(height: 6),
          if (_plan.isEmpty)
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 8),
              child: Text('Plan khaali hai — dashboard se generate karein.', style: TextStyle(fontSize: 12)),
            )
          else
            ..._plan.take(30).map((item) {
              final instruction = '${item['answer_text'] ?? ''}'.trim();
              final preview = instruction.isEmpty
                  ? 'Instruction nahi — Plan AI chalayein'
                  : instruction.replaceAll('\n', ' · ');
              return Card(
                margin: const EdgeInsets.only(bottom: 10),
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(12, 10, 8, 6),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Expanded(
                            child: Text(
                              '${item['name'] ?? item['phone'] ?? ''}',
                              style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700),
                            ),
                          ),
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                            decoration: BoxDecoration(
                              color: const Color(0xFFFFB020).withAlpha(22),
                              borderRadius: BorderRadius.circular(999),
                            ),
                            child: Text('${item['status'] ?? ''}',
                                style: const TextStyle(fontSize: 10, color: Color(0xFF12796B))),
                          ),
                        ],
                      ),
                      const SizedBox(height: 2),
                      Text('${item['phone'] ?? ''} · ${item['query_label'] ?? item['query_type'] ?? ''} · P${item['priority'] ?? 0}',
                          style: const TextStyle(fontSize: 11, color: Color(0xFFD3E2EE))),
                      const SizedBox(height: 6),
                      Text(preview,
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(
                            fontSize: 11.5,
                            height: 1.3,
                            color: instruction.isEmpty ? Colors.orange.shade800 : Color(0xFFF2F7FB),
                          )),
                      Row(
                        children: [
                          TextButton.icon(
                            onPressed: () => _showInstruction(item),
                            icon: const Icon(Icons.notes, size: 16),
                            label: const Text('Instruction', style: TextStyle(fontSize: 12)),
                          ),
                          const Spacer(),
                          FilledButton.icon(
                            onPressed: _busy ? null : () => _call(item),
                            icon: const Icon(Icons.call, size: 16),
                            label: const Text('Call'),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
              );
            }),
          const SizedBox(height: 14),
          Row(children: [
            const Expanded(child: Text('Calls (inbound + outbound)', style: TextStyle(fontWeight: FontWeight.w700))),
            IconButton(onPressed: _busy ? null : _load, icon: const Icon(Icons.refresh, size: 18)),
          ]),
          if (_calls.isEmpty)
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 8),
              child: Text('Abhi koi call nahi.', style: TextStyle(fontSize: 12)),
            )
          else
            ..._calls.take(30).map((call) {
              final out = '${call['direction']}' == 'outbound';
              return ListTile(
                dense: true,
                leading: Icon(out ? Icons.call_made : Icons.call_received,
                    size: 18, color: out ? const Color(0xFFFFB020) : const Color(0xFFD98A1F)),
                title: Text('${out ? call['to_number'] : call['from_number'] ?? ''}',
                    style: const TextStyle(fontSize: 13)),
                subtitle: Text('${out ? 'Outbound' : 'Inbound'} · ${call['status'] ?? ''} · ${call['started_at'] ?? ''}',
                    style: const TextStyle(fontSize: 11)),
                trailing: Text('${call['duration'] ?? 0}s', style: const TextStyle(fontSize: 11)),
              );
            }),
        ],
      ),
    );
  }
  void _toast(String text) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));
  }

  Future<void> _liveInstruction(Map<String, dynamic> call, {bool suggest = false}) async {
    final id = call['id'] as int;
    var text = (call['instruction'] ?? '').toString();
    if (suggest) {
      try {
        final r = await widget.api.liveSuggest(id);
        text = (r['suggestion'] ?? '').toString();
      } catch (e) {
        _toast('AI suggestion fail: $e');
        return;
      }
    }
    if (!mounted) return;
    final controller = TextEditingController(text: text);
    final result = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Live instruction'),
        content: TextField(
          controller: controller,
          maxLines: 8,
          decoration: const InputDecoration(hintText: 'Shubh ko kya karna hai…'),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Band')),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, controller.text.trim()),
            child: const Text('Bhejein'),
          ),
        ],
      ),
    );
    if (result == null || result.isEmpty) return;
    try {
      await widget.api.sendLiveInstruction(id, result);
      _toast('Instruction bhej diya');
      _load();
    } catch (e) {
      _toast('Fail: $e');
    }
  }
}

// --------------------------------------------------------- KB training page
class KbTrainPage extends StatefulWidget {
  const KbTrainPage({super.key, required this.api});
  final Api api;

  @override
  State<KbTrainPage> createState() => _KbTrainPageState();
}

class _KbTrainPageState extends State<KbTrainPage> {
  bool _busy = true;
  List<dynamic> _drafts = [];
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _busy = true);
    try {
      final items = await widget.api.kbDrafts();
      if (!mounted) return;
      setState(() {
        _drafts = items;
        _error = null;
      });
    } catch (e) {
      if (mounted) setState(() => _error = '$e');
    }
    if (mounted) setState(() => _busy = false);
  }

  void _toast(String text) {
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(text)));
  }

  Future<void> _uploadPdf() async {
    try {
      final path = await widget.api.pickFile('application/pdf');
      if (path == null) return;
      setState(() => _busy = true);
      final res = await widget.api.trainPdf(path);
      _toast('${res['drafts'] ?? 0} draft bane${res['note'] != null && '${res['note']}'.isNotEmpty ? ' · ${res['note']}' : ''}');
      await _load();
    } catch (e) {
      _toast('PDF fail: $e');
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _pasteText() async {
    final controller = TextEditingController();
    final text = await showDialog<String>(
      context: context,
      builder: (_) => AlertDialog(
        title: const Text('Text / transcript se training'),
        content: SizedBox(
          width: double.maxFinite,
          child: TextField(
            controller: controller,
            maxLines: 8,
            decoration: const InputDecoration(
              hintText: 'user: ...\nagent: ...',
            ),
          ),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
          FilledButton(
            onPressed: () => Navigator.pop(context, controller.text),
            child: const Text('Drafts banao'),
          ),
        ],
      ),
    );
    if (text == null || text.trim().length < 20) return;
    try {
      setState(() => _busy = true);
      final res = await widget.api.trainText(text);
      _toast('${res['drafts'] ?? 0} draft bane');
      await _load();
    } catch (e) {
      _toast('Text fail: $e');
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _act(dynamic draft, bool approve) async {
    final id = draft['id'] is int ? draft['id'] as int : int.tryParse('${draft['id']}') ?? 0;
    try {
      if (approve) {
        await widget.api.approveDraft(id);
      } else {
        await widget.api.rejectDraft(id);
      }
      _toast(approve ? 'Live ho gaya' : 'Hata diya');
      await _load();
    } catch (e) {
      _toast('Fail: $e');
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('KB training')),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(12, 10, 12, 4),
            child: Row(
              children: [
                Expanded(
                  child: FilledButton.icon(
                    onPressed: _busy ? null : _uploadPdf,
                    icon: const Icon(Icons.upload_file, size: 18),
                    label: const Text('PDF'),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: FilledButton.icon(
                    onPressed: _busy ? null : _pasteText,
                    icon: const Icon(Icons.notes, size: 18),
                    label: const Text('Text'),
                  ),
                ),
                IconButton(onPressed: _busy ? null : _load, icon: const Icon(Icons.refresh)),
              ],
            ),
          ),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 12),
            child: Row(
              children: [
                Text('${_drafts.length} draft pending',
                    style: const TextStyle(fontSize: 12, color: Color(0xFFD3E2EE))),
                const Spacer(),
                if (_busy) const SizedBox(height: 14, width: 14, child: CircularProgressIndicator(strokeWidth: 2)),
              ],
            ),
          ),
          if (_error != null)
            Padding(
              padding: const EdgeInsets.all(12),
              child: Text('Error: $_error', style: const TextStyle(color: Color(0xFFC0392B), fontSize: 12)),
            ),
          Expanded(
            child: _drafts.isEmpty && !_busy
                ? const Center(child: Text('Koi draft nahi — PDF ya text se training chalayein.',
                    style: TextStyle(fontSize: 12)))
                : ListView.builder(
                    padding: const EdgeInsets.all(12),
                    itemCount: _drafts.length,
                    itemBuilder: (context, i) {
                      final d = _drafts[i];
                      return Card(
                        margin: const EdgeInsets.only(bottom: 10),
                        child: Padding(
                          padding: const EdgeInsets.all(10),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text('${d['category'] ?? ''}'.toUpperCase(),
                                  style: const TextStyle(fontSize: 10, color: Color(0xFFC2D3E2))),
                              const SizedBox(height: 4),
                              Text('${d['question'] ?? ''}',
                                  style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13)),
                              const SizedBox(height: 4),
                              Text('${d['answer'] ?? ''}', style: const TextStyle(fontSize: 12)),
                              const SizedBox(height: 6),
                              Row(
                                children: [
                                  Text('${d['tags'] ?? ''} · ${d['created_at'] ?? ''}',
                                      style: const TextStyle(fontSize: 10, color: Color(0xFFC2D3E2))),
                                  const Spacer(),
                                  TextButton(onPressed: () => _act(d, false), child: const Text('Hatao')),
                                  FilledButton(onPressed: () => _act(d, true), child: const Text('Live')),
                                ],
                              ),
                            ],
                          ),
                        ),
                      );
                    },
                  ),
          ),
        ],
      ),
    );
  }
}

// ------------------------------------------------------------ call detail
class CallDetailPage extends StatefulWidget {
  const CallDetailPage({super.key, required this.api, required this.callId});
  final Api api;
  final int callId;

  @override
  State<CallDetailPage> createState() => _CallDetailPageState();
}

class _CallDetailPageState extends State<CallDetailPage> {
  bool _busy = true;
  Map<String, dynamic> _call = {};

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _busy = true);
    try {
      final data = await widget.api.callDetail(widget.callId);
      if (mounted) setState(() => _call = data);
    } catch (_) {}
    if (mounted) setState(() => _busy = false);
  }

  Widget _row(String label, String value) {
    if (value.trim().isEmpty) return const SizedBox.shrink();
    return Padding(
      padding: const EdgeInsets.only(bottom: 6),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 96,
            child: Text(label, style: const TextStyle(fontSize: 11.5, color: Color(0xFFD3E2EE))),
          ),
          Expanded(
            child: Text(value, style: const TextStyle(fontSize: 13, height: 1.35)),
          ),
        ],
      ),
    );
  }

  Widget _block(String title, String body) {
    if (body.trim().isEmpty) return const SizedBox.shrink();
    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(title, style: const TextStyle(fontSize: 11, color: Color(0xFFC2D3E2))),
            const SizedBox(height: 6),
            SelectableText(body, style: const TextStyle(fontSize: 12.5, height: 1.45)),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final outbound = '${_call['direction']}' == 'outbound';
    return Scaffold(
      appBar: AppBar(
        title: Text(outbound ? 'Outbound call' : 'Inbound call'),
        actions: [
          IconButton(onPressed: _busy ? null : _load, icon: const Icon(Icons.refresh)),
        ],
      ),
      body: _busy && _call.isEmpty
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.all(12),
              children: [
                Card(
                  child: Padding(
                    padding: const EdgeInsets.all(14),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Row(
                          children: [
                            Icon(outbound ? Icons.call_made : Icons.call_received,
                                size: 18, color: const Color(0xFFFFB020)),
                            const SizedBox(width: 8),
                            Expanded(
                              child: Text(
                                '${outbound ? _call['to'] : _call['from']}',
                                style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700),
                              ),
                            ),
                            Text('${_call['duration_label'] ?? ''}',
                                style: const TextStyle(fontSize: 12, color: Color(0xFFD3E2EE))),
                          ],
                        ),
                        const SizedBox(height: 10),
                        _row('Status', '${_call['status'] ?? ''}'),
                        _row('Topic', '${_call['query_label'] ?? ''}'),
                        _row('Started', '${_call['started_ist'] ?? ''}'),
                        _row('Disposition', '${_call['disposition'] ?? ''}'),
                      ],
                    ),
                  ),
                ),
                _block('Summary', '${_call['summary'] ?? ''}'),
                _block('Within-call instruction', '${_call['instruction'] ?? ''}'),
                _block('Transcript', '${_call['transcript'] ?? ''}'),
                if ('${_call['recording_url'] ?? ''}'.isNotEmpty)
                  Card(
                    margin: const EdgeInsets.only(bottom: 10),
                    child: ListTile(
                      dense: true,
                      leading: const Icon(Icons.play_circle_outline, color: Color(0xFF0F1D38)),
                      title: const Text('Recording', style: TextStyle(fontSize: 13)),
                      subtitle: SelectableText('${_call['recording_url']}',
                          style: const TextStyle(fontSize: 10.5)),
                    ),
                  ),
                if (!outbound)
                  Padding(
                    padding: const EdgeInsets.only(top: 6),
                    child: FilledButton.icon(
                      onPressed: () => Navigator.push(
                        context,
                        MaterialPageRoute(
                          builder: (_) => OutboundPlanPage(api: widget.api),
                        ),
                      ),
                      icon: const Icon(Icons.replay, size: 18),
                      label: const Text('Outbound plan kholen'),
                    ),
                  ),
              ],
            ),
    );
  }
}

// --------------------------------------------------- outbound plan (page)
class OutboundPlanPage extends StatelessWidget {
  const OutboundPlanPage({super.key, required this.api});
  final Api api;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFF0A1622),
      appBar: AppBar(
        title: const Text('Outbound plan'),
        actions: const [],
      ),
      body: McpTab(api: api),
    );
  }
}

// ------------------------------------------------------------- app guide
class AppGuidePage extends StatelessWidget {
  const AppGuidePage({super.key});

  Widget _section(String title, List<String> lines) {
    return Card(
      margin: const EdgeInsets.only(bottom: 12),
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(title,
                style: const TextStyle(
                    fontSize: 14, fontWeight: FontWeight.w700, color: Color(0xFF2BFF88))),
            const SizedBox(height: 8),
            for (final line in lines)
              Padding(
                padding: const EdgeInsets.only(bottom: 6),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text('•  ', style: TextStyle(color: Color(0xFF2BFF88))),
                    Expanded(
                      child: Text(line,
                          style: const TextStyle(fontSize: 12.5, height: 1.45)),
                    ),
                  ],
                ),
              ),
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('App guide')),
      body: ListView(
        padding: const EdgeInsets.all(12),
        children: [
          _section('RGT Call Manager kya hai', [
            'RGT Gola Gaddi mandi ka call aur enquiry system — inbound calls, outbound follow-up aur knowledge base, sab ek app me.',
            'Voice agent "Shubh" Samvaad par chalta hai; saara data call manager ke apne server (Render) aur database (Neon) me aata hai.',
            'Kisan app, Admin app aur Khatabook se data sync hota hai, taaki ek hi jagah poora record rahe.',
          ]),
          _section('Inbound call ka flow', [
            '1. Kisan call karta hai — call Samvaad ke number par jaati hai, Shubh baat karta hai.',
            '2. Call khatam hone par Samvaad webhook bhejta hai (transcript, recording, duration).',
            '3. Webhook pehle rgt-mcp server par aata hai, jo use call manager ko forward karta hai.',
            '4. Call manager call record, summary aur topic bana kar database me rakhta hai.',
            '5. App ke Calls tab me entry dikhti hai — tap karke transcript, summary aur recording dekh sakte hain.',
          ]),
          _section('Outbound call ka flow', [
            '1. MCP tab me "Plan AI" dabayein — system purani calls, pending balance aur KB se ek plan banata hai.',
            '2. Har plan item me instruction hoti hai: kya baat karni hai, kya poochhna hai.',
            '3. "Call" dabane par instruction ke saath Samvaad se call jaati hai (display ID 8310433838).',
            '4. Call ke baad uska data bhi wahi inbound wale flow se app me aata hai.',
            '5. Instruction call ke dauraan bhi badal sakte hain — per-call note ke roop me save hota hai.',
          ]),
          _section('Knowledge base (training)', [
            'More → KB training: call recording, PDF ya text se naye sawaal-jawab bante hain.',
            'Naye jawab pehle DRAFT rehte hain — bina approve kiye agent unhe use nahi karta.',
            '"Live" dabane par entry turant agent ke paas chali jaati hai.',
          ]),
          _section('Tabs ka matlab', [
            'Home — aaj ke calls, enquiries aur plan ka summary.',
            'Calls — inbound + outbound list, tap par poori detail.',
            'Enquiries — kisan ke sawaal aur unka status.',
            'Plan — outbound plan items.',
            'MCP — Samvaad/rgt-mcp/DB status, Plan AI aur call list.',
            'More — KB training, audio upload, team, app guide.',
          ]),
          _section('Server aur data', [
            'Backend: Render par Python (FastAPI) — app ka saara logic yahin.',
            'Database: Neon Postgres — calls, enquiries, plan aur KB entries.',
            'MCP server: rgt-mcp (Render) — Samvaad ke tools aur webhook relay.',
            'Voice: Samvaad (Sarvam) — agent Shubh, number +91 80642 69488.',
          ]),
          _section('RGT Group', [
            'RGT Gola Gaddi — Telhara, Nalanda, Bihar.',
            'Group: RGT The Smart Choice, RGT Mandi Godi, RGT Modern Hospital, RGT World School, Velvet Crown, Bhojpatra, RGT Nexus Hub, Baba Sidhhnath Mandir Foundation, RGT Memorial Foundation.',
            'App version: 1.49.0 · build 21-12-2026',
          ]),
        ],
      ),
    );
  }
}
