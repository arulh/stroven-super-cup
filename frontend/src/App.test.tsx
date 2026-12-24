import React from 'react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import App from './App';

const player = {
  handle: 'niko',
  name: 'niko',
  elo: 1234.5,
  played: 12,
  wins: 9,
  losses: 3,
  win_pct: 75,
};

const responses: Record<string, unknown> = {
  '/api/leaderboard': { players: [player] },
  '/api/players': { players: [player] },
  '/api/player-stats': {
    players: [{ ...player, current_elo: 1234.5, all_time_high: 1250 }],
  },
  '/api/player/niko': { player, recent: [] },
  '/api/matches': { matches: [] },
  '/api/rating-history': { history: [{ match: 0, niko: 1000 }] },
};

beforeEach(() => {
  window.history.pushState({}, '', '/');
  global.fetch = jest.fn(async (url: string) => ({
    ok: true,
    json: async () => responses[new URL(url).pathname],
  })) as unknown as typeof fetch;
});

test('home page shows players from the API', async () => {
  render(<App />);
  expect(
    screen.getByRole('heading', { name: 'STROVEN SUPER CUP' })
  ).toBeInTheDocument();
  expect((await screen.findAllByText(/^niko$/i)).length).toBeGreaterThan(0);
  expect((await screen.findAllByText(/1234\.5|1235/)).length).toBeGreaterThan(0);
});

test('navigation opens the About page', async () => {
  render(<App />);
  userEvent.click(screen.getByRole('link', { name: 'About' }));
  expect(
    await screen.findByRole('heading', { name: 'ABOUT THE CUP' })
  ).toBeInTheDocument();
});
