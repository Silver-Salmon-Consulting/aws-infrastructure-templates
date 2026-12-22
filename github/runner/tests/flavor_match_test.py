#!/usr/bin/env python3
"""Tests how the runner Lambdas read flavors from SSM and match jobs to them.

  python github/runner/tests/flavor_match_test.py        needs PyYAML

The Lambda code is taken out of the runner template and run with boto3 replaced by a
stand-in that serves the flavor parameters.
"""
import json
import os
import sys
import unittest.mock as mock

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "..", "github-actions-fargate-runner.yaml")


class Loader(yaml.SafeLoader):
    pass


# CloudFormation's short forms (!Ref, !If ...) are not needed here.
Loader.add_multi_constructor("!", lambda loader, suffix, node: None)


class Env(dict):
    def __missing__(self, key):
        return ""


def parameter(name, **flavor):
    return {"Name": name, "Value": json.dumps(flavor)}


SMALL = parameter("/gha-runner/t/flavor/maa-small", label="maa-small", taskDefinition="arn:td:small:3",
                  arch="arm64", spot=False, reuse=True)
LARGE = parameter("/gha-runner/t/flavor/maa-large", label="Maa-Large", taskDefinition="arn:td:large:1",
                  arch="x64", spot=True, reuse=False)
BROKEN = {"Name": "/gha-runner/t/flavor/broken", "Value": "not json"}
NO_TASK = parameter("/gha-runner/t/flavor/no-task", label="no-task", arch="x64")
BAD_ARCH = parameter("/gha-runner/t/flavor/bad-arch", label="bad-arch", taskDefinition="arn:td:x:1", arch="riscv")


def load(name, pages):
    with open(TEMPLATE) as f:
        code = yaml.load(f, Loader)["Resources"][name]["Properties"]["Code"]["ZipFile"]
    boto3 = mock.MagicMock()
    paginate = boto3.client.return_value.get_paginator.return_value.paginate
    paginate.return_value = pages
    namespace = {}
    env = Env({"FLAVOR_PREFIX": "/gha-runner/t"})
    with mock.patch.dict(sys.modules, {"boto3": boto3}), mock.patch.object(os, "environ", env):
        exec(compile(code, name, "exec"), namespace)
    return namespace, paginate


PAGES = [{"Parameters": [SMALL, BROKEN]}, {"Parameters": [LARGE, NO_TASK, BAD_ARCH]}]

# The webhook accepts a job that names exactly one known flavor.
webhook, paginate = load("WebhookFunction", PAGES)
assert sorted(webhook["flavors"]()) == ["maa-large", "maa-small"], webhook["flavors"]()
paginate.assert_called_once_with(Path="/gha-runner/t/flavor")
ours = webhook["ours"]
assert ours({"self-hosted", "linux", "arm64", "maa-small"})
assert ours({"maa-large"}), "labels are compared in lower case"
assert ours({"self-hosted", "x64", "maa-large"})
assert not ours({"self-hosted"}), "no flavor"
assert not ours({"maa-small", "maa-large"}), "two flavors"
assert not ours({"maa-small", "ubuntu-latest"}), "a label no flavor owns"
assert not ours({"broken"}) and not ours({"no-task"}) and not ours({"bad-arch"}), "bad parameters are ignored"
paginate.assert_called_once()  # all of that came from one read: it is kept for a minute
print("ok   the webhook matches a job to exactly one flavor, and ignores bad parameters")

# After a minute the flavors are read again, so a new or deleted flavor takes effect.
paginate.return_value = [{"Parameters": [SMALL]}]
with mock.patch.object(webhook["time"], "time", return_value=webhook["time"].time() + 61):
    assert not ours({"maa-large"}) and ours({"maa-small"})
assert paginate.call_count == 2
print("ok   the webhook reads the flavors again after a minute")

# Scale-up picks the flavor's task definition and architecture label.
scale_up, _ = load("ScaleUpFunction", PAGES)
labels, flavor = scale_up["plan"](["self-hosted", "Maa-Small", "linux"])
assert labels == ["self-hosted", "linux", "arm64", "maa-small"], labels
assert flavor["taskDefinition"] == "arn:td:small:3"
labels, flavor = scale_up["plan"](["MAA-LARGE"])
assert labels == ["self-hosted", "linux", "x64", "Maa-Large"], labels
assert flavor["spot"] is True
assert scale_up["plan"](["self-hosted", "unknown"]) is None
print("ok   scale-up plans a runner from the flavor's SSM parameter")

# The reuse Lambda only reuses flavors with reuse on.
reuse, _ = load("ReuseFunction", PAGES)
assert sorted(reuse["reusable"]()) == ["maa-small"], reuse["reusable"]()
print("ok   the reuse Lambda knows only flavors with reuse on")

print("All checks passed")
