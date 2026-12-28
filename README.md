# gh-merge-meter

Count the pull requests you authored that have been merged. The extension asks GitHub for your author total, so a PR you merged for someone else stays out of the count.

## Usage

You need Python 3.9 or later and an authenticated GitHub CLI.

```sh
gh extension install sdye1337/gh-merge-meter
gh merge-meter
gh merge-meter --json
```

For example, an account with 20 merged pull requests would see this output.

```text
@example authored 20 merged pull requests.
108 more to reach 128.
```

The milestones of 2, 16, 128 and 1,024 come from the [community guide to Pull Shark](https://github.com/christianalberto/github-profile-achievements#pull-shark). GitHub determines which contributions qualify. Check your [profile achievements](https://docs.github.com/en/account-and-profile/reference/profile-reference#earning-achievements) to see the badges you earned.

The extension makes a read-only request using your active account. The total can include private work. Output includes your login and counts. Keep that in mind when sharing a screenshot.

## Local checks

```sh
python3 -m unittest -v
./gh-merge-meter --help
```

The tests run offline.
