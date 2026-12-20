import 'package:flutter/material.dart';

import 'api.dart';

const _amber = Color(0xFFD98A1F);
const _green = Color(0xFF1F8A55);
const _red = Color(0xFFC0392B);

Widget _pill(String text, Color color) => Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.12),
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
  const _Loader({super.key});
  @override
  Widget build(BuildContext context) =>
      const Center(child: CircularProgressIndicator());
}

class _ErrorBox extends StatelessWidget {
  const _ErrorBox(this.message, this.onRetry, {super.key});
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

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: () async => setState(() => _future = widget.api.stats()),
      child: FutureBuilder<Map<String, dynamic>>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) {
            return const _Loader();
          }
          if (snapshot.hasError) {
            return _ErrorBox('${snapshot.error}',
                () => setState(() => _future = widget.api.stats()));
          }
          final stats = (snapshot.data?['stats'] ?? {}) as Map<String, dynamic>;
          final plan = (snapshot.data?['plan'] ?? {}) as Map<String, dynamic>;
          final kb = (snapshot.data?['kb'] ?? {}) as Map<String, dynamic>;
          final topics = (snapshot.data?['query_types'] ?? []) as List;

          return ListView(
            padding: const EdgeInsets.all(16),
            children: [
              Wrap(spacing: 12, runSpacing: 12, children: [
                _Kpi('Inbound calls', '${stats['total'] ?? 0}', '${stats['today'] ?? 0} aaj'),
                _Kpi('Answer rate', '${stats['answer_rate'] ?? 0}%',
                    '${stats['answered'] ?? 0} answered'),
                _Kpi('Missed', '${stats['missed'] ?? 0}', 'callback chahiye', color: _red),
                _Kpi('Outbound pending', '${plan['open'] ?? 0}', '${plan['total'] ?? 0} total'),
              ]),
              const SizedBox(height: 20),
              const Text('Query topics', style: TextStyle(fontWeight: FontWeight.w700)),
              const SizedBox(height: 8),
              ...topics.map((row) {
                final r = row as Map<String, dynamic>;
                final pct = (r['pct'] ?? 0) as num;
                return Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(children: [
                        Expanded(child: Text('${r['query_label'] ?? r['query_type']}')),
                        Text('${r['n']}'),
                      ]),
                      const SizedBox(height: 4),
                      LinearProgressIndicator(
                        value: pct / 100,
                        minHeight: 6,
                        backgroundColor: Colors.black12,
                        valueColor: const AlwaysStoppedAnimation(_amber),
                      ),
                    ],
                  ),
                );
              }),
              const SizedBox(height: 16),
              Text('Knowledge base: ${kb['total'] ?? 0} entries',
                  style: const TextStyle(color: Colors.black54)),
            ],
          );
        },
      ),
    );
  }
}

class _Kpi extends StatelessWidget {
  const _Kpi(this.label, this.value, this.sub, {this.color});
  final String label;
  final String value;
  final String sub;
  final Color? color;

  @override
  Widget build(BuildContext context) => Container(
        width: 160,
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(12),
          border: Border.all(color: Colors.black12),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(label.toUpperCase(),
                style: const TextStyle(fontSize: 10.5, color: Colors.black54)),
            const SizedBox(height: 4),
            Text(value,
                style: TextStyle(
                    fontSize: 22, fontWeight: FontWeight.w700, color: color)),
            Text(sub, style: const TextStyle(fontSize: 11, color: Colors.black54)),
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

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: () async => setState(() => _future = widget.api.calls()),
      child: FutureBuilder<List<Map<String, dynamic>>>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) {
            return const _Loader();
          }
          if (snapshot.hasError) {
            return _ErrorBox('${snapshot.error}',
                () => setState(() => _future = widget.api.calls()));
          }
          final rows = snapshot.data ?? [];
          if (rows.isEmpty) {
            return const Center(child: Text('Koi call nahi mili'));
          }
          return ListView.separated(
            itemCount: rows.length,
            separatorBuilder: (_, __) => const Divider(height: 1),
            itemBuilder: (context, index) {
              final call = rows[index];
              return ListTile(
                leading: Icon(
                  call['direction'] == 'outbound' ? Icons.call_made : Icons.call_received,
                  color: _statusColor('${call['status']}'),
                ),
                title: Text('${call['from']}'),
                subtitle: Text(
                    '${call['started_ist']} · ${call['query_label']} · ${call['duration']}s'),
                trailing: _pill('${call['status']}', _statusColor('${call['status']}')),
                onTap: () => showModalBottomSheet(
                  context: context,
                  showDragHandle: true,
                  builder: (_) => Padding(
                    padding: const EdgeInsets.fromLTRB(20, 0, 20, 28),
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('${call['from']}',
                            style: const TextStyle(
                                fontSize: 18, fontWeight: FontWeight.w700)),
                        const SizedBox(height: 8),
                        Text('Topic: ${call['query_label']}'),
                        Text('Status: ${call['status']}'),
                        Text('Duration: ${call['duration']}s'),
                        if (call['summary'] != null) ...[
                          const SizedBox(height: 12),
                          Text('${call['summary']}'),
                        ],
                        if (call['recording_url'] != null) ...[
                          const SizedBox(height: 12),
                          SelectableText('Recording: ${call['recording_url']}',
                              style: const TextStyle(fontSize: 12)),
                        ],
                      ],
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

// ----------------------------------------------------------------------- plan
class PlanTab extends StatefulWidget {
  const PlanTab({super.key, required this.api});
  final Api api;

  @override
  State<PlanTab> createState() => _PlanTabState();
}

class _PlanTabState extends State<PlanTab> {
  late Future<List<Map<String, dynamic>>> _future;

  @override
  void initState() {
    super.initState();
    _future = widget.api.plan();
  }

  void _reload() => setState(() => _future = widget.api.plan());

  Future<void> _changeStatus(Map<String, dynamic> item, String status) async {
    try {
      await widget.api.setPlanStatus(item['id'] as int, status);
      _reload();
    } catch (e) {
      if (!mounted) return;
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text('Update fail: $e')));
    }
  }

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: () async => _reload(),
      child: FutureBuilder<List<Map<String, dynamic>>>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) {
            return const _Loader();
          }
          if (snapshot.hasError) {
            return _ErrorBox('${snapshot.error}', _reload);
          }
          final rows = snapshot.data ?? [];
          if (rows.isEmpty) {
            return const Center(child: Text('Plan khaali hai'));
          }
          return ListView.builder(
            padding: const EdgeInsets.all(12),
            itemCount: rows.length,
            itemBuilder: (context, index) {
              final item = rows[index];
              return Card(
                margin: const EdgeInsets.only(bottom: 12),
                child: ExpansionTile(
                  leading: CircleAvatar(
                    backgroundColor: _amber.withValues(alpha: 0.15),
                    child: Text('${item['priority']}',
                        style: const TextStyle(fontSize: 12, color: _amber)),
                  ),
                  title: Text('${item['name'] ?? item['phone']}'),
                  subtitle: Text(
                      '${item['phone']} · ${item['query_label']} · ${item['status_label']}'),
                  childrenPadding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
                  children: [
                    Align(
                      alignment: Alignment.centerLeft,
                      child: Text('Jawab: ${item['answer'] ?? '—'}'),
                    ),
                    const SizedBox(height: 10),
                    Align(
                      alignment: Alignment.centerLeft,
                      child: Text('Script:\n${item['script'] ?? ''}',
                          style: const TextStyle(fontSize: 12.5)),
                    ),
                    const SizedBox(height: 10),
                    Wrap(spacing: 8, children: [
                      FilledButton.tonal(
                          onPressed: () => _changeStatus(item, 'called'),
                          child: const Text('Called')),
                      FilledButton.tonal(
                          onPressed: () => _changeStatus(item, 'answered'),
                          child: const Text('Answered')),
                      FilledButton.tonal(
                          onPressed: () => _changeStatus(item, 'converted'),
                          child: const Text('Converted')),
                      TextButton(
                          onPressed: () => _changeStatus(item, 'not_interested'),
                          child: const Text('Not interested')),
                    ]),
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
          decoration: const InputDecoration(
              hintText: 'Admin se confirm karke jawab likhein'),
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
          FilledButton(
              onPressed: () => Navigator.pop(context, controller.text.trim()),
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
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text('Save fail: $e')));
    }
  }

  @override
  Widget build(BuildContext context) {
    return RefreshIndicator(
      onRefresh: () async => _reload(),
      child: FutureBuilder<List<Map<String, dynamic>>>(
        future: _future,
        builder: (context, snapshot) {
          if (snapshot.connectionState == ConnectionState.waiting) {
            return const _Loader();
          }
          if (snapshot.hasError) {
            return _ErrorBox('${snapshot.error}', _reload);
          }
          final rows = snapshot.data ?? [];
          if (rows.isEmpty) {
            return const Center(child: Text('Koi enquiry nahi'));
          }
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
                  subtitle: Text(
                      '${item['query'] ?? ''}\n${item['query_label']} · ${item['created_ist']}'),
                  isThreeLine: true,
                  trailing: open
                      ? FilledButton(onPressed: () => _answer(item), child: const Text('Jawab'))
                      : _pill('answered', _green),
                  onTap: open ? () => _answer(item) : null,
                ),
              );
            },
          );
        },
      ),
    );
  }
}
