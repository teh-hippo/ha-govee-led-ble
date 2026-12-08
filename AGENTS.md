# Agent instructions for `ha-govee-led-ble`

## Read before planning

1. [Architecture](docs/rebuild/architecture.md): principles (§1), layers, terms and design.
2. [Known problems](docs/rebuild/known-problems.md): what is knowingly wrong; check it before changing an area.
3. [CONTRIBUTING](CONTRIBUTING.md): commands, [code standards](CONTRIBUTING.md#code-standards),
   [tests](CONTRIBUTING.md#tests) and [review](CONTRIBUTING.md#review-and-change-design). Every change meets them.
4. [Models](docs/models.md): a model's files, and the evidence each needs, starting with how to study the reference.

Adding, repairing or affirming a model: the [`govee-model` skill](.github/skills/govee-model/SKILL.md); read it as
instructions on any agent platform. Moving one over from master: also [migration](docs/migration.md).
Working in [`tests/`](tests/AGENTS.md) or [`models/`](custom_components/ha_govee_led_ble/models/AGENTS.md): read its
`AGENTS.md` too.

The `govee-rc` and `govee-resolve` skills describe master until lock-in: never use them for design here.

## Never write

In the repository, commits, issues and PRs: never name the app studied for the protocol or say how it was studied;
call it "the reference". No vendor code, vendor identifiers, private notes or paths outside the repository. No
credentials. Commits stay local until the operator approves a push.

## Devices

Never control a lamp without the operator's approval for that lamp. Never test DreamView clear-members or delete.

## Git

Keep local rebase recovery refs outside `refs/heads/` and use `--no-update-refs` from the first invocation.
