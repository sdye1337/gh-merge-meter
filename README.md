# gh-merge-meter

Count the pull requests you authored that have been merged. The extension asks GitHub for your author total, so a PR you merged for someone else stays out of the count.

## Usage

You need Python 3.9 or later and an authenticated GitHub CLI.

```sh
gh extension install sdye1337/gh-merge-meter
gh merge-meter
gh merge-meter --community
gh merge-meter --json
```

For example, an account with 20 merged pull requests would see this output.

```text
@example authored 20 merged pull requests.
108 more to reach 128.
```

The milestones of 2, 16, 128 and 1,024 come from the [community guide to Pull Shark](https://github.com/christianalberto/github-profile-achievements#pull-shark). GitHub determines which contributions qualify. Check your [profile achievements](https://docs.github.com/en/account-and-profile/reference/profile-reference#earning-achievements) to see the badges you earned.

The extension makes read-only requests using your active account. The PR total can include private work. Output includes your login and counts. Keep that in mind when sharing a screenshot.

## Answers and stars

Run `gh merge-meter --community` to see two more counts and a link to your achievements page. For example, someone with one accepted answer and a project with ten stars would see these lines.

```text
1/2 accepted answers in public project discussions.
10/16 stars on your most starred public repo (forks excluded).
```

- **Answers** count when a public repository discussion marks your reply as the answer. Hidden replies and [GitHub Community discussions](https://github.com/orgs/community/discussions/106536) are excluded. The scan reads at most 100 accepted replies per request and skips the comment text.
- **Stars** come from the single most starred public repository you own, excluding forks. Two projects with eight stars each count as eight here.

The targets for [Galaxy Brain](https://github.com/christianalberto/github-profile-achievements#galaxy-brain) and [Starstruck](https://github.com/christianalberto/github-profile-achievements#starstruck) are community estimates. These counts reflect what is visible now. A repo can lose stars or change visibility after GitHub awards a badge.

Combine the options with `gh merge-meter --community --breakdown --json`. The `community` object gives the count, next milestone and remaining amount for each metric. At the highest tracked tier, `next_milestone` is `null` and `remaining` is zero.

## Merge breakdown

Run `gh merge-meter --breakdown` to group merged PRs by repository visibility. It also counts your own PRs that you merged with zero recorded reviews. That count can overlap all three groups. Add `--json` for scripts.

This mode reads up to 100 PRs per request. It uses current repository visibility and review counts, which can change after a merge. It skips repository names, PR titles and descriptions. If the total changes while the scan runs, try again.

## Local checks

```sh
python3 -m unittest -v
./gh-merge-meter --help
```

The tests run offline.
