# pmuellerch.workstation.github_asset_digest

Internal helper: resolves the sha256 digest GitHub publishes for one release
asset and returns it as a fact (`sha256:<hex>`), ready to be used as the
`checksum:` of `ansible.builtin.get_url`. It is consumed by other roles of this
collection with `include_role`; it installs nothing and is not meant to be
listed in a play on its own.

## What it does

Many tools installed by this collection publish no checksum file. GitHub does
publish a per-asset `digest` in the release metadata, so the checksum can be
derived at run time for the pinned version instead of being kept in sync by
hand when Renovate bumps it. This role holds that logic in one place:

1. `GET https://api.github.com/repos/<repo>/releases/tags/<tag>` with
   `ansible.builtin.uri` and `return_content: true` (no temp directory, no file,
   nothing to clean up).
2. Picks the `digest` of the asset whose `name` equals the requested name.
3. Fails with `GitHub published no sha256 digest for <asset> (<tag>); cannot
   verify the download.` when the digest is missing or is not a `sha256:` one.
4. Stores the value in the fact named by `github_asset_digest_result_var`.

## Variables

### Inputs

| Variable | Default | Description |
| --- | --- | --- |
| `github_asset_digest_repo` | required | GitHub repository as `owner/repo` |
| `github_asset_digest_tag` | required | Complete release tag including any prefix (`v1.2.3`, `xcp-v1.2.3`) |
| `github_asset_digest_asset` | required | Exact file name of the release asset |
| `github_asset_digest_result_var` | required | Name of the fact that receives `sha256:<hex>` |
| `github_asset_digest_token` | `""` | Optional GitHub API token (Bearer) to raise the rate limit; the request is `no_log` when it is set |
| `github_asset_digest_retries` | `3` | Retries of the metadata request after a transport or HTTP error |
| `github_asset_digest_delay` | `15` | Seconds between retries |

### Output

The fact named by `github_asset_digest_result_var`: `sha256:<hex>` on a normal
run, an empty string under `--check`.

## Usage example

```yaml
- name: Resolve the jaq checksum
  ansible.builtin.include_role:
    name: pmuellerch.workstation.github_asset_digest
    apply:
      tags: [jaq, cli_tools]
  vars:
    github_asset_digest_repo: 01mf02/jaq
    github_asset_digest_tag: "v{{ cli_tools_jaq_version }}"
    github_asset_digest_asset: jaq-x86_64-unknown-linux-gnu
    github_asset_digest_token: "{{ cli_tools_github_api_token }}"
    github_asset_digest_result_var: cli_tools_jaq_checksum
  when: not ansible_check_mode and cli_tools_jaq_needs_install
  tags: [jaq, cli_tools]

- name: Install jaq binary to /usr/local/bin
  ansible.builtin.get_url:
    url: "https://github.com/01mf02/jaq/releases/download/v{{ cli_tools_jaq_version }}/jaq-x86_64-unknown-linux-gnu"
    dest: /usr/local/bin/jaq
    checksum: "{{ cli_tools_jaq_checksum }}"
    mode: "0755"
  become: true
  when: not ansible_check_mode and cli_tools_jaq_needs_install
  tags: [jaq, cli_tools]
```

## Notes

- **Tags.** Tags do not reach an included role by themselves: the consumer puts
  `apply: tags: [...]` on the `include_role` and the same tags on the include
  task, so `--tags <tool>` runs the helper too. The role itself defines no tags.
- **Standalone consumers.** Every input is passed in; the role reads no state
  from the caller, so a consumer works with `--tags` on its own.
- **Check mode.** Under `--check` no request is made and the result fact is set
  to an empty string, so later references do not fail. Consumers keep their
  own `not ansible_check_mode` guard on the download that uses the fact, since
  an empty checksum is not valid for `get_url`.
- **Proxy.** The request is made by `uri` on the target host and honours the
  `http_proxy`/`https_proxy` environment of the calling play (play-level
  `environment:`), as the other download tasks do.
- **Privileges.** None needed. `become` is inherited from the calling task, so
  a consumer that installs per user can pass `become: false` on the include.
- **Result fact name.** The caller chooses it, so one consumer can resolve
  several assets in a row. The helper also leaves the private facts
  `_github_asset_digest_release` and `_github_asset_digest_value` on the host.
- **Limitations.** Only github.com release assets that carry a `digest` are
  supported (releases or assets without one fail with the message above rather
  than being downloaded unverified). The
  checksum is the one GitHub itself reports, so it protects against corrupted or
  swapped downloads but not against a compromised upstream release.
  Release-metadata mechanisms other than GitHub's (for example electron-builder's
  `latest-linux.yml`) are not covered.

## Testing

```bash
cd roles/github_asset_digest && molecule test
```

The scenario resolves the digest of a real, pinned release asset (jaq, version read from
`cli_tools` defaults) over the network, uses it as a `get_url` checksum, and checks the
failure for an unknown asset. It passes `GH_TOKEN` to the helper when set and otherwise runs
unauthenticated, which can hit GitHub's 60 requests/hour per-IP limit on a busy network. It
needs network access to `api.github.com`. Consumer roles are additionally covered by their
own scenarios.

Check mode is not part of the scenario: a task-level `check_mode: true` does not
set `ansible_check_mode`, so only a real `--check` run exercises that branch.

## Platforms

| OS | Tested |
| --- | --- |
| Ubuntu 24.04 | yes |
