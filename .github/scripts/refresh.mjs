import { execFileSync } from 'node:child_process';
import { readFileSync, writeFileSync } from 'node:fs';

const root = new URL('../../', import.meta.url);
const api = (...args) => JSON.parse(execFileSync('gh', ['api', ...args], {
  encoding: 'utf8', maxBuffer: 8 * 1024 * 1024,
}));
const events = api('users/aiwithabidi/events/public?per_page=100');
const actions = {
  'IssuesEvent/opened': 'Opened an issue',
  'PullRequestEvent/opened': 'Opened a pull request',
  'ReleaseEvent/published': 'Published a release',
};
const excluded = /phi|gh-commit-king|boys.*girls.*club|(?:^|[/.\-_])bgc(?:[/.\-_]|$)|\.env/i;
const rows = [];
const seen = new Set();
for (const event of events) {
  const repo = event.repo?.name ?? '';
  const label = actions[`${event.type}/${event.payload?.action}`];
  if (!event.public || event.actor?.login !== 'aiwithabidi' || !label) continue;
  if (!/^[\w.-]+\/[\w.-]+$/.test(repo) || excluded.test(repo)) continue;
  const date = new Date(event.created_at).toISOString().slice(0, 10);
  const key = `${repo}/${event.type}`;
  if (seen.has(key)) continue;
  const item = event.payload.issue ?? event.payload.pull_request ?? event.payload.release;
  const number = item?.number ?? event.payload.number;
  const page = event.type === 'IssuesEvent' ? 'issues' : 'pull';
  const url = event.type === 'ReleaseEvent' ? item?.html_url :
    Number.isSafeInteger(number) && number > 0 ? `https://github.com/${repo}/${page}/${number}` : null;
  if (!url || !url.startsWith(`https://github.com/${repo}/`) || /[()\s]/.test(url) || excluded.test(url)) continue;
  rows.push(`- ${date} · [${label} in ${repo}](${url})`);
  seen.add(key);
  if (rows.length === 3) break;
}

function replaceSection(source, name, content) {
  const first = `<!-- ${name}:start -->`;
  const last = `<!-- ${name}:end -->`;
  if (source.split(first).length !== 2 || source.split(last).length !== 2 || source.indexOf(last) < source.indexOf(first)) {
    throw Error(`Invalid ${name} markers`);
  }
  return source.slice(0, source.indexOf(first)) + [first, content, last].join('\n') +
    source.slice(source.indexOf(last) + last.length);
}

const path = new URL('README.md', root);
const original = readFileSync(path, 'utf8');
const updated = replaceSection(original, 'activity', rows.join('\n') || 'No recent public issues, pull requests, or releases in the event feed.');
if (updated !== original) writeFileSync(path, updated);
