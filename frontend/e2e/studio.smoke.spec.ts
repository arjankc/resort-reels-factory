import { test, expect } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';

const artifactDir = path.resolve(__dirname, '../../data/test-artifacts/playwright');

test.beforeAll(() => {
  fs.mkdirSync(artifactDir, { recursive: true });
});

test('studio loads and health is reachable', async ({ page, request }) => {
  const health = await request.get('http://127.0.0.1:8000/api/health');
  expect(health.ok()).toBeTruthy();
  const body = await health.json();
  expect(body.status).toBe('ok');

  const consoleErrors: string[] = [];
  page.on('console', (msg) => {
    if (msg.type() === 'error') consoleErrors.push(msg.text());
  });
  page.on('pageerror', (err) => consoleErrors.push(String(err)));

  await page.goto('/');
  await expect(page).toHaveTitle(/resort|reel/i);
  await page.screenshot({ path: path.join(artifactDir, 'studio-home.png'), fullPage: true });

  // Soft assert: capture console noise for humans; do not fail on third-party noise alone
  fs.writeFileSync(path.join(artifactDir, 'console-errors.json'), JSON.stringify(consoleErrors, null, 2));
});
