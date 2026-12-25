---
description: What the phenix host needs before you install anything, including Ubuntu 24.04, KVM, Docker, Git LFS, and oras, and how to check each.
tags:
  - role:range-builder
---

# Prepare the host

You need one machine with these properties:

- **Operating system:** Ubuntu 24.04 on x86-64 with `/dev/kvm`. The `kvm-ok` command (package
  `cpu-checker`) tells you if KVM works. On a cloud VM, turn on nested virtualization.
- **CPU, memory, and disk** for your variant. See [Pick a variant](variants.md#what-the-host-needs).
- **Software:** Docker with the Compose plugin, Git, [Git LFS](https://git-lfs.com/), and
  [oras](https://oras.land/docs/installation). oras pulls the VM images from the registry.
- **Internet access** while you set up. The running range needs none.

Install the small tools, and make sure the others are there:

```shell
sudo apt update
sudo apt install -y git git-lfs cpu-checker
git lfs install
kvm-ok                      # must say "KVM acceleration can be used"
docker compose version      # install Docker Engine first if this fails
oras version                # install it from oras.land first if this fails
```

Next: [Install phenix](install.md).
