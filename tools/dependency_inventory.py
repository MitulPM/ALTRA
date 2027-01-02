#!/usr/bin/env python3
"""Review-only ALTRA repository dependency/license inventory; no network or installation."""
import argparse, ast, hashlib, json, pathlib, re, sys, tomllib

ROOT = pathlib.Path(__file__).resolve().parents[1]
SHA256 = re.compile(r"[0-9a-f]{64}")
SHA1 = re.compile(r"[0-9a-f]{40}")
ACTION = re.compile(r"^\s*(?:-\s*)?uses:\s*([^\s#]+)", re.M)
URL = re.compile(r"https://[^\s'\x22<>]+")
LICENSES = ("LICENSE", "NOTICE", "sdk/python/LICENSE",
            "docs/licenses/Arm-Optimized-Routines-LICENSE.txt",
            "docs/licenses/BLOOD-MIT.txt", "docs/licenses/BLOOD-THIRD-PARTY-NOTICES.md",
            "docs/licenses/BLOOD-UNICODE-LICENSE.txt", "docs/licenses/llama.cpp-MIT.txt")
# Exact approved artifact digests; only qualification fixtures, never redistributed.
ARTIFACTS = {
    "https://huggingface.co/openai/whisper-tiny/resolve/169d4a4341b33bc18d8881c4b69c2e104e1cc0af/model.safetensors": ("7ebd0e69e78190ffe1438491fa05cc1f5c1aa3a4c4db3bc1723adbb551ea2395","Apache-2.0 publisher model card; no bundled weights","exact bounded native Whisper-tiny prefix encoder qualification"),
    "https://huggingface.co/bigcode/tiny_starcoder_py/resolve/8547527bef0bc927268c1653cce6948c5c242dd1/model.safetensors": ("15fa942f055b618d5ca6283f5c27278a475ff12e53dc704b9658ffd5160d4021","BigCode OpenRAIL-M publisher terms; external model, no redistribution or bundled weights","optional exact native GPTBigCode MQA qualification"),
    "https://huggingface.co/bigcode/tiny_starcoder_py/resolve/8547527bef0bc927268c1653cce6948c5c242dd1/config.json": ("5961dd4e9a1f649c509cee1a4936cda489b165dc38b33127d39623a8f13490a5","BigCode OpenRAIL-M publisher metadata","qualification metadata only"),
    "https://raw.githubusercontent.com/openai/whisper/31243bad24cc746f07d4c8bfdd2d974872cb1803/whisper/assets/mel_filters.npz": ("7450ae70723a5ef9d341e3cee628c7cb0177f36ce42c44b7ed2bf3325f0f6d4c","MIT OpenAI Whisper; exact official filter table only","native audio frontend qualification only, no model weights"),
    "https://huggingface.co/openai/whisper-tiny/resolve/169d4a4341b33bc18d8881c4b69c2e104e1cc0af/config.json": ("ffdccec4f3211f4c63310f2b7098f309fe70f3952cedc5e4d11e43f5b2379b98","Apache-2.0 official publisher","qualification metadata only"),
    "https://huggingface.co/openai/whisper-tiny/resolve/169d4a4341b33bc18d8881c4b69c2e104e1cc0af/preprocessor_config.json": ("9b5cd03a36fbb8a627c64d98a5b5b126ead95a77720723944487311f0110b666","Apache-2.0 official publisher","qualification metadata only"),
    "https://huggingface.co/google-t5/t5-small/resolve/df1b051c49625cf57a3d0d8d3863ed4d13564fe4/model.safetensors": ("bd944e5f1b3ad9b70dd9d00010a517059e19265671076b8b0a4a58d9491842bc","Apache-2.0 publisher model card; no bundled weights","exact T5-small F32 bounded raw encoder-decoder qualification"),
    "https://huggingface.co/HuggingFaceTB/SmolVLM-256M-Instruct/resolve/d039ab0d4b9311b617e8ffec1d06c8464364aeb3/model.safetensors": ("74dea5904032e5ae99a2e0eef5179e6ac0f1dedc3ab0c7c2a5d4d387c843203e","Apache-2.0 publisher model card; no bundled weights","optional exact publisher BF16 auxiliary connector qualification, not VLM inference"),
    "https://huggingface.co/HuggingFaceTB/SmolVLM-256M-Instruct/resolve/d039ab0d4b9311b617e8ffec1d06c8464364aeb3/config.json": ("b70fb4bfde88df9eeebc9d8ff523733b8bf70d6c9b06c610325960e06ae9db52","Apache-2.0 publisher model card","qualification metadata only"),
    "https://huggingface.co/allenai/OLMo-2-0425-1B-GGUF/resolve/d4cd762e4f991e42421f5340290afeff8c5ff146/OLMo-2-0425-1B-Q4_K_M.gguf": ("ba60879f11e0beeea54027ba1ccb9cd1485aa0d822f563cc611b48a53e227c0d","Apache-2.0 publisher model card; no bundled weights","exact official OLMo2 1B native raw CPU qualification"),
    "https://huggingface.co/ibm-granite/granite-4.0-350m-GGUF/resolve/e9eb7109c8415b16669bb0a2207c151babc4d18a/granite-4.0-350m-Q8_0.gguf": ("9595dafb4ed15aa02512c8ea26188744192a6f09530eae0a2747bd3ada96cd36","Apache-2.0 publisher model card; no bundled weights","exact official Granite 4.0 350M native raw CPU qualification"),
    "https://huggingface.co/Qwen/Qwen3-0.6B-FP8/resolve/e5be08033360965ceca7b0ffd72d521a51331ce0/tokenizer.json": ("aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4","Apache-2.0 publisher model card","qualification metadata only"),
    "https://huggingface.co/Qwen/Qwen3-0.6B-FP8/resolve/e5be08033360965ceca7b0ffd72d521a51331ce0/tokenizer_config.json": ("d5d09f07b48c3086c508b30d1c9114bd1189145b74e982a265350c923acd8101","Apache-2.0 publisher model card","qualification metadata only"),
    "https://huggingface.co/Qwen/Qwen3-0.6B-FP8/resolve/e5be08033360965ceca7b0ffd72d521a51331ce0/config.json": ("06cfd761f687dc74c366a546949c2896b18854a647dac9ea6e43b849d57dbd47","Apache-2.0 publisher model card","qualification metadata only"),
    "https://huggingface.co/Qwen/Qwen3-0.6B-FP8/resolve/e5be08033360965ceca7b0ffd72d521a51331ce0/model.safetensors": ("0ea0df1b2e16e0039d33f7381a47a157735963ac201e9dc4780be174a2283510","Apache-2.0; no bundled weights","optional hosted exact FP8 projection and full conversion qualification"),
    "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-AWQ/resolve/db09cd27ead7fee40cdee309693cf83601b9c899/tokenizer.json": ("c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539","Apache-2.0 publisher model card","qualification metadata only"),
    "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-AWQ/resolve/db09cd27ead7fee40cdee309693cf83601b9c899/tokenizer_config.json": ("5b5d4f65d0acd3b2d56a35b56d374a36cbc1c8fa5cf3b3febbbfabf22f359583","Apache-2.0 publisher model card","qualification metadata only"),
    "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GPTQ-Int4/resolve/c1da1a1c02295e216f275064b3df494628284359/tokenizer.json": ("22bfef58b74d2fa40f402ac0c8d638d9e54d12137da2e2c7e9f32a1e7534e42f","Apache-2.0 publisher model card","qualification metadata only"),
    "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GPTQ-Int4/resolve/c1da1a1c02295e216f275064b3df494628284359/tokenizer_config.json": ("e655ea4ae4391d0d1ff98f4483206cd8f0e99dd25f79ee82d791dcea73ca2367","Apache-2.0 publisher model card","qualification metadata only"),
    "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-AWQ/resolve/db09cd27ead7fee40cdee309693cf83601b9c899/config.json": ("bd20ae34a91eb38230b870d39f56677d1cda1e8b6688ad627e6efb6ca9f44090","Apache-2.0 publisher model card","qualification metadata only"),
    "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-AWQ/resolve/db09cd27ead7fee40cdee309693cf83601b9c899/model.safetensors": ("c50d807b7bed7ff314308972e0f4bcf4e5a70bc60ad88fc7df53940831ed0c1b","Apache-2.0; no bundled weights","optional hosted exact AWQ projection dequant qualification"),
    "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GPTQ-Int4/resolve/c1da1a1c02295e216f275064b3df494628284359/config.json": ("91e75496c27fe4281b892ef56467a7153b1e7c285651081466ff1e3c8fa431a5","Apache-2.0 publisher model card","qualification metadata only"),
    "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GPTQ-Int4/resolve/c1da1a1c02295e216f275064b3df494628284359/model.safetensors": ("44a35e86a46fe9735e3d8bc85a3c015a6d5d51dbf9917f907b18593dbe8bac3a","Apache-2.0; no bundled weights","optional hosted exact GPTQ projection dequant qualification"),
    "https://huggingface.co/unsloth/Qwen3-0.6B-GGUF/resolve/233b3855f89029f46416b3e8fe5970c79b2ad25d/Qwen3-0.6B-UD-Q4_K_XL.gguf": ("b9c5cabd4572a8baa0025d40692f92c6bc16f1898f425438be292fb625b246f0","Apache-2.0 publisher model card; no bundled weights","optional hosted exact publisher UD artifact import and native raw inference; not official recipe generation"),
    "https://github.com/NixOS/patchelf/releases/download/0.19.2/patchelf-0.19.2-x86_64.tar.gz": ("2abdc34fbe949c995a1baa4ec310896a085588a45a99cd0d726851bdfac2a4bb","GPL-3.0-or-later; upstream static artifact, no redistribution by ALTRA","optional hosted Nix ELF relocation test only"),
    "https://snapshot.ubuntu.com/ubuntu/20260710T000000Z/pool/universe/q/qemu/qemu-user-static_8.2.2+ds-0ubuntu1.18_amd64.deb": ("5bb397f66063efa349f6fd5cb3b68cd96f29edd0994e4ba5115cf0859a716bf0","QEMU GPL-2.0 upstream; bundled distro components separately licensed, not redistributed","optional hosted rootless emulated ISA qualification only"),
    # Official pinned source license: https://github.com/openai/codex/blob/rust-v0.180.0/LICENSE
    "https://github.com/openai/codex/releases/download/rust-v0.180.0/codex-x86_64-unknown-linux-musl.tar.gz": ("5e71d014a798f154f0bf569f7b3b580b6506ddc3981fadbe8c7947c9bb8ea008","Apache-2.0 upstream source; bundled third-party notices not independently qualified","optional isolated named-host reference test only"),
    # Upstream pinned tag license: https://github.com/anomalyco/opencode/blob/v2.7.0/LICENSE
    "https://github.com/anomalyco/opencode/releases/download/v2.7.0/opencode-linux-x64.tar.gz": ("da3079ad0a80fa2c4c751ac5a14e1d6f7877f2529cbc417a039fe563e7171c60","MIT upstream source; bundled third-party notices not independently qualified","optional isolated named-host reference test only"),
    "https://huggingface.co/sentence-transformers/paraphrase-MiniLM-L3-v2/resolve/4ca70771034acceecb2e72475f72050fcdde4ddc/model.safetensors": ("cf1e4e2d420c664973037c3c73125d7a8fc69952495093ef8f50596f8943a433","Apache-2.0; no bundled weights","qualification weight"),
    "https://huggingface.co/sentence-transformers/paraphrase-MiniLM-L3-v2/resolve/4ca70771034acceecb2e72475f72050fcdde4ddc/config.json": ("fc00f0ca1c3380f17937a4050908dd2cf743c36bebe437cf448b8aa4e7ddfe4d","Apache-2.0; no bundled weights","qualification metadata only"),
    "https://huggingface.co/sentence-transformers/paraphrase-MiniLM-L3-v2/resolve/4ca70771034acceecb2e72475f72050fcdde4ddc/vocab.txt": ("07eced375cec144d27c900241f3e339478dec958f92fddbc551f295c992038a3","Apache-2.0; no bundled weights","qualification metadata only"),
    "https://huggingface.co/sentence-transformers/paraphrase-MiniLM-L3-v2/resolve/4ca70771034acceecb2e72475f72050fcdde4ddc/tokenizer.json": ("a9576e4dadfe7f78f071a1c00ba6902cc83ec6ed7e9b590ee974950bd4d54393","Apache-2.0; no bundled weights","qualification metadata only"),
    "https://huggingface.co/sentence-transformers/paraphrase-MiniLM-L3-v2/resolve/4ca70771034acceecb2e72475f72050fcdde4ddc/1_Pooling/config.json": ("4be450dde3b0273bb9787637cfbd28fe04a7ba6ab9d36ac48e92b11e350ffc23","Apache-2.0; no bundled weights","qualification metadata only"),
    "https://huggingface.co/sentence-transformers/paraphrase-MiniLM-L3-v2/resolve/4ca70771034acceecb2e72475f72050fcdde4ddc/sentence_bert_config.json": ("70f4448f31320443fe3557cacea5abf2dcc4915dda8c80646bec9f3bb0aa5a1f","Apache-2.0; no bundled weights","qualification metadata only"),
    "https://huggingface.co/sentence-transformers/paraphrase-MiniLM-L3-v2/resolve/4ca70771034acceecb2e72475f72050fcdde4ddc/modules.json": ("8f4b264b80206c830bebbdcae377e137925650a433b689343a63bdc9b3145460","Apache-2.0; no bundled weights","qualification metadata only"),
    "https://huggingface.co/google-t5/t5-small/resolve/3479082dc36f8a4730936ef1c9b88cd8b0835c53/tokenizer.json": ("d2acde0d8d71dd30a711834b07781b9c89feaac33fd332f60507699282740066","Apache-2.0","qualification metadata only"),
    "https://huggingface.co/google-t5/t5-small/resolve/3479082dc36f8a4730936ef1c9b88cd8b0835c53/spiece.model": ("d60acb128cf7b7f2536e8f38a5b18a05535c9e14c7a355904270e15b0945ea86","Apache-2.0","qualification metadata only"),
    "https://huggingface.co/google-bert/bert-base-uncased/resolve/5546055f03398095e385d7dc625e636cc8910bf2/vocab.txt": ("07eced375cec144d27c900241f3e339478dec958f92fddbc551f295c992038a3","Apache-2.0","qualification metadata only"),
    "https://huggingface.co/google-bert/bert-base-uncased/resolve/5546055f03398095e385d7dc625e636cc8910bf2/tokenizer.json": ("ce64fce797c24f68df90b40a3f74f579b336a493db14bd583fd520ea0d8c9a98","Apache-2.0","qualification metadata only"),
    "https://raw.githubusercontent.com/google-research/bert/d66a146741588fb208450bde15aa7db143baaa69/tokenization.py": ("576f8e709eaa59c999a8aed3f32c581487d59ab47079fe64b3d3fa457bc7fb34","Apache-2.0","reference test only"),
    "https://huggingface.co/Qwen/Qwen2.5-Coder-0.5B-Instruct-GGUF/resolve/ebb2015119c907b064c512bf053e945850b5875f/qwen2.5-coder-0.5b-instruct-q8_0.gguf": ("e1a77721fa97d412f121878223eec81fb4ae6f271e18f922d746711f67b344d1","Apache-2.0","qualification weight"),
    "https://github.com/anomalyco/blood/releases/download/v0.0.28/blood-0.0.28-linux-x86_64.tar.gz": ("6722f48ec0407017595c0539682077132385607710f1657e3766884a6483365b","MIT + upstream third-party notices","compiler"),
    "https://github.com/anomalyco/blood/releases/download/v0.0.28/blood-0.0.28-linux-arm64.tar.gz": ("657610f36a2c0b04148a651f2f1308f58ef304e11f2991a4b7e0ad2207db1bce","MIT + upstream third-party notices","compiler"),
    "https://github.com/anomalyco/blood/releases/download/v0.0.28/blood-0.0.28-macos-arm64.tar.gz": ("67037f4b13d6e8eacfd9f320dac2a02f9f6fe393263bed06d02ba281db2d9ee1","MIT + upstream third-party notices","compiler"),
    "https://github.com/anomalyco/blood/releases/download/v0.0.28/blood-0.0.28-windows-x86_64.zip": ("096ab95093b94792736121437f43f5eed7a240d14030196c126db79dd1f6aa0b","MIT + upstream third-party notices","compiler"),
    "https://github.com/ggml-org/llama.cpp/releases/download/b13368/llama-b13368-bin-ubuntu-x64.tar.gz": ("20bc773e5520fd593df1cd7f51d9845f4b7e565296fbda940db739727358ba83","MIT; comparator distribution notices","reference test only"),
    "https://huggingface.co/ggml-org/tiny-llamas/resolve/main/stories15M-q8_0.gguf": ("2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6","Original tinyllamas MIT; conversion fixture; mutable revision, exact file digest","qualification weight"),
    "https://huggingface.co/ggml-org/tiny-llamas/resolve/99dd1a73db5a37100bd4ae633f4cfce6560e1567/stories15M-q8_0.gguf": ("2eda49203f2f044f3dddf29a7dd7cc861ef5a0340f518a19613d73ba6d9c06b6","Original tinyllamas MIT; exact pinned conversion fixture; no bundled weights","qualification weight"),
    "https://huggingface.co/LiquidAI/LFM2.5-2.6B-GGUF/resolve/e7caca5d835a3901a8e0d63e94009429bafafdfc/LFM2.5-2.6B-Q8_0.gguf": ("1e22128dfa128bdfb684da167e74e072d0a056baa7d06d9f280291e2839b0fc9","LFM Open License 1.0; no bundled weights","qualification weight"),
    "https://huggingface.co/LiquidAI/LFM2-8B-A1B-GGUF/resolve/145e98524a2ed11d35a45e0080febcee063749b6/LFM2-8B-A1B-Q8_0.gguf": ("3c16f68b363abb19ce4a210e1c6814703f703a3449ca66e79132c89a506a6f20","Model redistribution license not qualified; no bundled weights","qualification weight"),
    "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q8_0.gguf": ("ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e","Apache-2.0","qualification weight"),
    "https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/resolve/23749fefcc72300e3a2ad315e1317431b06b590a/Qwen3-0.6B-Q8_0.gguf": ("9465e63a22add5354d9bb4b99e90117043c7124007664907259bd16d043bb031","Apache-2.0","qualification weight"),
    "https://huggingface.co/HuggingFaceTB/smollm-135M-instruct-v0.2-Q8_0-GGUF/resolve/53066c72a815622e28d006aefbe32df6dd4b1835/smollm-135m-instruct-add-basics-q8_0.gguf": ("a98d3857b95b96c156d954780d28f39dcb35b642e72892ee08ddff70719e6220","Apache-2.0","qualification weight"),
    "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/resolve/7ae557604adf67be50417f59c2c2f167def9a775/config.json": ("18e18afcaccafade98daf13a54092927904649e1dd4eba8299ab717d5d94ff45","Apache-2.0","qualification metadata only"),
    "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/resolve/7ae557604adf67be50417f59c2c2f167def9a775/tokenizer.json": ("c0382117ea329cdf097041132f6d735924b697924d6f6fc3945713e96ce87539","Apache-2.0","qualification metadata only"),
    "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/resolve/7ae557604adf67be50417f59c2c2f167def9a775/tokenizer_config.json": ("5b5d4f65d0acd3b2d56a35b56d374a36cbc1c8fa5cf3b3febbbfabf22f359583","Apache-2.0","qualification metadata only"),
    "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/resolve/7ae557604adf67be50417f59c2c2f167def9a775/model.safetensors": ("fdf756fa7fcbe7404d5c60e26bff1a0c8b8aa1f72ced49e7dd0210fe288fb7fe","Apache-2.0; no bundled weights","optional hosted official source conversion qualification weight"),
}
# Separate Mac compiler digest is populated from reviewed workflow below.
ACTIONS = {
    "actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683":"MIT",
    "actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02":"MIT",
    "actions/download-artifact@d3f86a106a0bac45b974a628896c90dbdf5c8093":"MIT",
}

# Hosted package-manager test-only Git source; never bundled or a runtime
# dependency. Git object identity is not an archive SHA-256.
SCOOP_GIT = {
    "name":"ScoopInstaller/Scoop", "repository":"https://github.com/ScoopInstaller/Scoop.git",
    "git_commit":"b588a06e41d920d2123ec70aee682bae14935939", "release_tag":"v0.5.3",
    "license":"Unlicense OR MIT",
    "license_source":"https://github.com/ScoopInstaller/Scoop/blob/b588a06e41d920d2123ec70aee682bae14935939/LICENSE",
    "scope":"optional hosted Windows local package-manager qualification only; no bundled runtime or public bucket",
    "identity_kind":"git-commit", "archive_sha256":None,
    "advisory_coordinate":{"commit":"b588a06e41d920d2123ec70aee682bae14935939"},
    "advisory_coverage_guaranteed":False,
    "script":"tests/verify_scoop_local.py",
    "workflows":[".github/workflows/windows-memory-probe.yml"],
}
def reviewed_git_sources(root):
    path=root/SCOOP_GIT["script"]
    source=ast.parse(path.read_text(encoding="utf-8"),filename=str(path))
    constants={}
    for node in source.body:
        if isinstance(node,ast.Assign):
            for target in node.targets:
                if isinstance(target,ast.Name) and target.id in ("SCOOP_REPO","SCOOP_COMMIT"):
                    if target.id in constants or not isinstance(node.value,ast.Constant) or not isinstance(node.value.value,str):
                        raise ValueError("Review changed Scoop Git source pin")
                    constants[target.id]=node.value.value
    if constants!={"SCOOP_REPO":SCOOP_GIT["repository"],"SCOOP_COMMIT":SCOOP_GIT["git_commit"]} or not SHA1.fullmatch(SCOOP_GIT["git_commit"]):
        raise ValueError("Review changed Scoop Git source pin")
    for workflow in SCOOP_GIT["workflows"]:
        if not re.search(r"(?m)^\s*python\s+tests/verify_scoop_local\.py\s+--packager\s", (root/workflow).read_text()):
            raise ValueError("Review changed hosted Scoop qualification invocation")
    return [SCOOP_GIT.copy()]

# OCI qualification image identity is the platform manifest and image-config
# digest, not an archive SHA or an advisory package coordinate.
ARCH_OCI = {
    "name":"Docker Official Image Arch Linux (linux/amd64)",
    "image":"docker.io/library/archlinux@sha256:9ccca94ec58f71476b79d64470ced56034830c287dc83008586feb05140bc2ba",
    "manifest_sha256":"9ccca94ec58f71476b79d64470ced56034830c287dc83008586feb05140bc2ba",
    "config_sha256":"d8db7b866b804eeb8f9ea00497403aee74b0492a35faa6ec8c873d03586716f5",
    "platform":"linux/amd64", "version_label":"20261227.0.654923",
    "license":"GPL-3.0-or-later image recipe label; base OS packages have individual licenses, no redistribution by ALTRA",
    "identity_source":"https://github.com/docker-library/repo-info/blob/master/repos/archlinux/remote/base.md",
    "upstream":"https://gitlab.archlinux.org/archlinux/archlinux-docker",
    "scope":"optional hosted disposable Arch pacman qualification only; not a bundled ALTRA runtime/container or public release",
    "archive_sha256":None,"advisory_coordinate":None,"advisory_coverage_guaranteed":False,
    "script":"tests/verify_arch_pacman.py","workflows":[".github/workflows/candidate-lifecycle-qualification.yml"],
}
OPENCODE_OCI = {
    "name":"Docker Official Image Python 3.12.16 slim-trixie (linux/amd64)",
    "image":"docker.io/library/python@sha256:c0f2c86bffc717a7b42cb53ff6022ff5f51f25f355ef496fca4b06b316e78fcd",
    "manifest_sha256":"c0f2c86bffc717a7b42cb53ff6022ff5f51f25f355ef496fca4b06b316e78fcd",
    "config_sha256":"723f5e668f1236dad0dddf33cafd94cf6761ae91d42885cc04213133fb41d6d9",
    "platform":"linux/amd64", "version_label":"3.12.16-slim-trixie",
    "license":"Python PSF license; Debian base OS packages have individual licenses; no redistribution or bundled image",
    "identity_source":"https://github.com/docker-library/repo-info/blob/master/repos/python/remote/3.12-slim-trixie.md",
    "upstream":"https://github.com/docker-library/python",
    "scope":"optional hosted disposable nonroot network-none OpenCode qualification only; not a bundled runtime",
    "archive_sha256":None,"advisory_coordinate":None,"advisory_coverage_guaranteed":False,
    "script":"tests/verify_opencode_docker.py","workflows":[".github/workflows/opencode-docker-qualification.yml"],
}
FEDORA_OCI = {
    "name":"Docker Official Image Fedora 44 (linux/amd64)",
    "image":"docker.io/library/fedora@sha256:b189269dfee735c54ebcd3b4e43ff2dc0d4a4b07855468970217c9df57968eb0",
    "manifest_sha256":"b189269dfee735c54ebcd3b4e43ff2dc0d4a4b07855468970217c9df57968eb0",
    "config_sha256":"6e30e4af8c68a6f52124e211a25334562455e368db32f53ac4cdf361a75b3b26",
    "platform":"linux/amd64","version_label":"44; DISTTAG=f44container",
    "license":"Fedora base and tool packages have individual licenses; rpm-build/rpm-sign GPL-2.0-or-later, GnuPG mixed licenses from official package metadata; no redistribution",
    "identity_source":"https://github.com/docker-library/repo-info/blob/master/repos/fedora/remote/44.md",
    "upstream":"https://fedoraproject.org/",
    "scope":"optional hosted disposable RPM build/sign/install qualification only; no ALTRA bundled image, tools or release",
    "archive_sha256":None,"advisory_coordinate":None,"advisory_coverage_guaranteed":False,
    "script":"tests/verify_rpm_local.py","workflows":[".github/workflows/rpm-local-qualification.yml"],
    "cpu_artifact_script":"tests/verify_oci_cpu.py","cpu_artifact_workflow":".github/workflows/oci-cpu-qualification.yml",
    "provisioned_direct_nevras":["rpm-build-6.0.2-1.fc44.x86_64","rpm-sign-6.0.2-1.fc44.x86_64","gnupg2-2.4.9-16.fc44.x86_64","gnupg2-gpg-agent-2.4.9-16.fc44.x86_64","gnupg2-gpgconf-2.4.9-16.fc44.x86_64","gnupg2-keyboxd-2.4.9-16.fc44.x86_64"],
    "provisioning":"official Fedora 44 fedora/updates GPG-checked packages in isolated builder; exact direct NEVRA and observed resolved package inventory, transitive package hashes not pre-pinned",
    "package_metadata_sources":["https://packages.fedoraproject.org/pkgs/rpm/rpm-build/","https://packages.fedoraproject.org/pkgs/rpm/rpm-sign/","https://packages.fedoraproject.org/pkgs/gnupg2/gnupg2/"],
}
def reviewed_fedora_oci(root):
    path=root/FEDORA_OCI["script"]
    parsed=ast.parse(path.read_text(encoding="utf-8"),filename=str(path));values={}
    for node in parsed.body:
        if isinstance(node,ast.Assign):
            for target in node.targets:
                if isinstance(target,ast.Name) and target.id in ("FEDORA_IMAGE","FEDORA_IMAGE_ID","DIRECT_TOOLS"):
                    if target.id in values:raise ValueError("Review changed Fedora qualification pin")
                    try:values[target.id]=ast.literal_eval(node.value)
                    except (ValueError,TypeError):raise ValueError("Review changed Fedora qualification pin") from None
    if values!={"FEDORA_IMAGE":FEDORA_OCI["image"],"FEDORA_IMAGE_ID":"sha256:"+FEDORA_OCI["config_sha256"],"DIRECT_TOOLS":FEDORA_OCI["provisioned_direct_nevras"]}:
        raise ValueError("Review changed Fedora qualification pin")
    for workflow in FEDORA_OCI["workflows"]:
        if not re.search(r"(?m)^\s*python3\s+tests/verify_rpm_local\.py\s+--source\s",(root/workflow).read_text()):
            raise ValueError("Review changed hosted Fedora RPM qualification invocation")
    cpu=ast.parse((root/FEDORA_OCI["cpu_artifact_script"]).read_text())
    imports=[node for node in cpu.body if isinstance(node,ast.ImportFrom) and node.module=="verify_rpm_local"]
    if len(imports)!=1 or [(v.name,v.asname) for v in imports[0].names][:2]!=[("FEDORA_IMAGE","BASE"),("FEDORA_IMAGE_ID","BASE_ID")]:
        raise ValueError("Review CPU artifact base pin inheritance")
    if not re.search(r"(?m)^\s*python3\s+tests/verify_oci_cpu\.py\s+--source\s",(root/FEDORA_OCI["cpu_artifact_workflow"]).read_text()):
        raise ValueError("Review CPU artifact invocation")
    return FEDORA_OCI.copy()
# Same exact official image bytes, independently verified harness invocation.
CODEX_OCI = {**OPENCODE_OCI,
    "scope":"optional hosted disposable nonroot network-none Codex named-host qualification only; not a bundled runtime",
    "script":"tests/verify_codex_docker.py","workflows":[".github/workflows/codex-docker-qualification.yml"],
}
NIX_OCI = {
    "name":"Official Nix project OCI image (linux/amd64)",
    "image":"docker.io/nixos/nix@sha256:0d27df6117ca4a3d8cf24ff931746dcaa0f3a3f1da7daab07e5599df34b30a6a",
    "manifest_sha256":"0d27df6117ca4a3d8cf24ff931746dcaa0f3a3f1da7daab07e5599df34b30a6a",
    "config_sha256":"9da8148e56d81375583fafb555e400c0a2b8bb5e6f1b861d9a8102de6bcf46c6",
    "platform":"linux/amd64","version_label":"2.36.1",
    "license":"Nix LGPL-2.1-or-later; image components individual licenses; no redistribution",
    "identity_source":"https://hub.docker.com/r/nixos/nix",
    "upstream":"https://github.com/NixOS/nix","scope":"optional hosted disposable offline Nix package qualification only",
    "archive_sha256":None,"advisory_coordinate":None,"advisory_coverage_guaranteed":False,
    "script":"tests/verify_nix_local.py","workflows":[".github/workflows/nix-local-qualification.yml"],
}
def reviewed_nix_oci(root):
    parsed=ast.parse((root/NIX_OCI["script"]).read_text());values={}
    for node in parsed.body:
        if isinstance(node,ast.Assign):
            for target in node.targets:
                if isinstance(target,ast.Name) and target.id in ("NIX_IMAGE","NIX_IMAGE_ID"):
                    if target.id in values:raise ValueError("Review changed Nix pin")
                    values[target.id]=ast.literal_eval(node.value)
    if values!={"NIX_IMAGE":NIX_OCI["image"],"NIX_IMAGE_ID":"sha256:"+NIX_OCI["config_sha256"]}:raise ValueError("Review changed Nix pin")
    for workflow in NIX_OCI["workflows"]:
        if not re.search(r"(?m)^\s*python3\s+tests/verify_nix_local\.py\s+--patcher\s",(root/workflow).read_text()):raise ValueError("Review Nix invocation")
    return NIX_OCI.copy()
# Exact official full Python image; previous slim image lacked system Git.
# Other qualification images and all runtime boundaries remain unchanged.
AIDER_OCI = {
    "name":"Docker Official Image Python 3.12.16-trixie full (linux/amd64)",
    "image":"docker.io/library/python@sha256:389e902ef17f72e4f0675962b09a07e584f26fab3d15f927926cade9dfcfa6c4",
    "manifest_sha256":"389e902ef17f72e4f0675962b09a07e584f26fab3d15f927926cade9dfcfa6c4",
    "config_sha256":"19cb58cb84890aba5904110d918126bfed5be047d20a0ac3e2d4f1daf96bd6d2",
    "index_sha256":"6a5147c10864953ec4f0bfb231392018cf6eef451f6226a1355f8009864d4a31",
    "platform":"linux/amd64","version_label":"3.12.16-trixie",
    "license":"Python PSF license; Debian/buildpack-deps packages individually licensed; no redistribution or bundled image; system package advisory/license inventory not independently complete",
    "identity_source":"https://registry-1.docker.io/v2/library/python/manifests/3.12.16-trixie",
    "official_repo_info":"https://github.com/docker-library/repo-info/blob/master/repos/python/remote/3.12-trixie.md",
    "upstream":"https://github.com/docker-library/python",
    "scope":"optional hosted disposable nonroot network-none Aider named-host qualification only; exact Python ABI/system Git and uname identity preflight; no bundled runtime, host package install or arbitrary agent process authorization",
    "archive_sha256":None,"advisory_coordinate":None,"advisory_coverage_guaranteed":False,
    "script":"tests/verify_aider_docker.py","workflows":[".github/workflows/aider-docker-qualification.yml"],
}
FULL_MLOCK_OCI = {**OPENCODE_OCI,
    "scope":"optional hosted disposable nonroot full Tiny model mlock qualification only; no bundled runtime or host resource mutation",
    "script":"tests/verify_full_model_mlock.py","workflows":[".github/workflows/full-model-mlock-qualification.yml"],"pin_location":"workflow",
}
DEBIAN_MANAGER_OCI = {**OPENCODE_OCI,
    "scope":"optional hosted disposable network-none Debian apt/dpkg candidate lifecycle; root confined to private container layer, unprivileged native inference, no owner installation or bundled runtime",
    "script":"tests/verify_deb_managed.py","workflows":[".github/workflows/debian-managed-qualification.yml"],"pin_location":"workflow",
}
# Exact Docker Official Debian platform manifests, observed from registry bytes.
DEBIAN_FLOOR_MATRIX = {
    "amd64": {"machine":"x86_64","runner":"ubuntu-24.04","target":"linux-x64",
        "compiler_url":"https://github.com/anomalyco/blood/releases/download/v0.0.28/blood-0.0.28-linux-x86_64.tar.gz",
        "compiler_sha":"6722f48ec0407017595c0539682077132385607710f1657e3766884a6483365b",
        "positive_image":"docker.io/library/debian@sha256:89752e4ca018819124905ecbc6990f385c0e2aab3b7cf7ccb104d7ad3fc5ab5b",
        "positive_config":"sha256:362aa3ebc3336239c844bb33a137240ce164844f65d8eb37d07be8a4e5618482",
        "negative_image":"docker.io/library/debian@sha256:70509c95d1857a3704c0a5d92ee2e0adac95f612a9386889d70760bfd7c1ebba",
        "negative_config":"sha256:d38033c65c2a9d9b288116787724b5bae6667f79d6e2592154042ba312759ff8"},
    "arm64": {"machine":"aarch64","runner":"ubuntu-24.04-arm","target":"linux-arm64",
        "compiler_url":"https://github.com/anomalyco/blood/releases/download/v0.0.28/blood-0.0.28-linux-arm64.tar.gz",
        "compiler_sha":"657610f36a2c0b04148a651f2f1308f58ef304e11f2991a4b7e0ad2207db1bce",
        "positive_image":"docker.io/library/debian@sha256:898b9f95fe67a02cfcc6bf94ad4876c4294e434edc9052e858cb430c2af40ec5",
        "positive_config":"sha256:dddf275c0c9e54ac4fed46f29c4432ad8278205a2a4f68c7cf7f918a6ea6a85d",
        "negative_image":"docker.io/library/debian@sha256:29e60bc6b8355ce47307cecadb843f25c9a1ee332ed8458039cc435262677bdc",
        "negative_config":"sha256:8b75590e0380c62845853d72b8564575aac352f07a9060add6309276c993dddc"},
}
DEBIAN_FLOOR_INDEX={"positive":"8fc23199a66929a35c183c2592c022cd5a99f07fd512fc0e1b9cee4b7329fe2c","negative":"e5b6442dd2e9684cf5e87d8338b5968f3b348636fc0be6d7850a381e3731a2bd"}
AIDER_RELEASE = {"requirement":"aider-chat==0.86.2","sha256":"64f6a0c66c9f4633ad9f479bca3e64ebcba02b9da03c6b604b74a44736b2416e","license":"Apache-2.0 upstream release classifier; bundled/transitive wheel notices not independently qualified","scope":"optional hosted actual Aider named-host witness only; no runtime dependency or redistribution","official_wheel_url":"https://files.pythonhosted.org/packages/75/f7/e20749d9a510673e7adf910b005e3efe4ceaf9c194f1dd40d6931a3f34b9/aider_chat-0.86.2-py3-none-any.whl"}
AIDER_METADATA = {"file":"docs/aider-official-metadata.json","sha256":"b5af877917d9b97c16af26552521b0a0f1642ca3e6c386f8616d3df1ac63f3ef","metadata_url":"https://pypi.org/pypi/aider-chat/0.86.2/json","requires_dist_entries":301,"scope":"exact publisher release requirement metadata; platform-applicable wheels resolved from official PyPI exact declared versions and digest-verified during hosted witness; full selected wheel lock and pip check receipt are per-run evidence, not pre-reviewed wheel hashes, complete advisory coverage, license SBOM or runtime dependency","transitive_wheel_hashes_pre_reviewed":False,"advisory_coverage_guaranteed":False}
def reviewed_aider_release(root):
    raw=(root/AIDER_METADATA["file"]).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=AIDER_METADATA["sha256"]:raise ValueError("Review changed Aider publisher metadata")
    md=json.loads(raw)
    if md["project"]!="aider-chat" or md["version"]!="0.86.2" or len(md["requires_dist"])!=AIDER_METADATA["requires_dist_entries"]:raise ValueError("Review changed Aider release requirements")
    matches=[x for x in md["official_files"] if x["packagetype"]=="bdist_wheel"] if "official_files" in md else []
    if len(matches)!=1 or matches[0]["url"]!=AIDER_RELEASE["official_wheel_url"] or matches[0]["digests"]["sha256"]!=AIDER_RELEASE["sha256"]:raise ValueError("Review changed Aider official wheel identity")
    parsed=ast.parse((root/"tests/prepare_aider_wheelhouse.py").read_text());values={}
    for node in parsed.body:
        if isinstance(node,ast.Assign):
            for target in node.targets:
                if isinstance(target,ast.Name) and target.id in ("VERSION","AIDER_SHA"):
                    if target.id in values:raise ValueError("Review duplicate Aider pin")
                    values[target.id]=ast.literal_eval(node.value)
    if values!={"VERSION":"0.86.2","AIDER_SHA":AIDER_RELEASE["sha256"]}:raise ValueError("Review changed Aider wheelhouse pin")
    flow=(root/AIDER_OCI["workflows"][0]).read_text()
    if "tests/prepare_aider_wheelhouse.py docs/aider-official-metadata.json" not in flow or not re.search(r"(?m)^\s*python3\s+tests/verify_aider_docker\.py\s+--inputs\s",flow):raise ValueError("Review changed Aider hosted witness invocation")
    return AIDER_RELEASE.copy(),AIDER_METADATA.copy()
def reviewed_aider_oci(root):
    parsed=ast.parse((root/AIDER_OCI["script"]).read_text());values={}
    for node in parsed.body:
        if isinstance(node,ast.Assign):
            for target in node.targets:
                if isinstance(target,ast.Name) and target.id in ("IMAGE","IMAGE_ID","IMAGE_INDEX"):
                    if target.id in values:raise ValueError("Review duplicate Aider OCI pin")
                    values[target.id]=ast.literal_eval(node.value)
    if values!={"IMAGE":AIDER_OCI["image"],"IMAGE_ID":"sha256:"+AIDER_OCI["config_sha256"],"IMAGE_INDEX":"sha256:"+AIDER_OCI["index_sha256"]}:raise ValueError("Review changed official Aider qualification OCI pin")
    source=(root/AIDER_OCI["script"]).read_text()
    for fragment in ("base['official_host_metadata']=official_host_metadata()", "'--network','none','--user','65534:65534','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges'", "target=/inputs,readonly", "im.get('Id'),im.get('Os'),im.get('Architecture')"):
        if fragment not in source:raise ValueError("Review changed Aider isolation or metadata preflight")
    flow=(root/AIDER_OCI["workflows"][0]).read_text()
    if not re.search(r"(?m)^\s*python3\s+tests/verify_aider_docker\.py\s+--inputs\s",flow):raise ValueError("Review changed Aider OCI invocation")
    return AIDER_OCI.copy()
def reviewed_mlock_oci(root):
    x=FULL_MLOCK_OCI;flow=(root/x["workflows"][0]).read_text()
    if not re.search(r"(?m)^\s*image="+re.escape(x["image"])+r"\s*$",flow) or ('test "$(docker image inspect "$image" --format \'{{.Id}}\')" = sha256:'+x["config_sha256"]) not in flow:raise ValueError("Review changed full-model mlock OCI pin")
    if not (root/x["script"]).is_file():raise ValueError("Missing mlock qualification script")
    for fragment in ("docker run --rm --platform linux/amd64 --network none --cgroupns private","--ulimit memlock=67108864:67108864","--read-only --cap-drop ALL","--security-opt no-new-privileges","python3 -u /repo/tests/verify_full_model_mlock.py --binary /inputs/altra --tiny /inputs/tiny.gguf --output /evidence/result.json"):
        if fragment not in flow:raise ValueError("Review changed mlock OCI qualification invocation")
    return x.copy()
def reviewed_debian_manager_oci(root):
    x=DEBIAN_MANAGER_OCI;flow=(root/x["workflows"][0]).read_text()
    if not re.search(r"(?m)^\s*image="+re.escape(x["image"])+r"\s*$",flow) or ('test "$(docker image inspect "$image" --format \'{{.Id}}\')" = sha256:'+x["config_sha256"]) not in flow:raise ValueError("Review changed Debian manager OCI pin")
    if not (root/x["script"]).is_file():raise ValueError("Missing Debian manager witness")
    for fragment in ("docker run --rm --platform linux/amd64 --network none --cgroupns private","--user 0:0 --cap-drop ALL --cap-add CHOWN --cap-add DAC_OVERRIDE --cap-add FOWNER --cap-add SETUID --cap-add SETGID","--security-opt no-new-privileges",'--mount "type=bind,source=$td/inputs,target=/inputs,readonly"','--mount "type=bind,source=$GITHUB_WORKSPACE,target=/repo,readonly"',"python3 -u /repo/tests/verify_deb_managed.py --package /inputs/altra-dev.deb"):
        if fragment not in flow:raise ValueError("Review changed Debian manager qualification invocation")
    return x.copy()
def reviewed_debian_floor_oci(root):
    workflows=[".github/workflows/debian-floor-qualification.yml",".github/workflows/c10r6-installed-matrix.yml"];script="tests/verify_debian_floor.py"
    if not (root/script).is_file():raise ValueError("Missing Debian floor verifier")
    for workflow in workflows:
        flow=(root/workflow).read_text()
        found={}
        for arch,body in re.findall(r"(?m)^          - arch: (\S+)\n((?:            [^\n]+\n)+)",flow):
            if arch in found:raise ValueError("Duplicate Debian floor matrix arch")
            fields=re.findall(r"(?m)^            (\w+): (\S+)\s*$",body)
            if len(fields)!=len(dict(fields)):raise ValueError("Duplicate Debian floor matrix field")
            found[arch]=dict(fields)
        if found!=DEBIAN_FLOOR_MATRIX:raise ValueError("Review changed exact Debian floor matrix")
        bindings={"ARCH":"arch","MACHINE":"machine","TARGET":"target","COMPILER_URL":"compiler_url","COMPILER_SHA":"compiler_sha","POSITIVE_IMAGE":"positive_image","POSITIVE_CONFIG":"positive_config","NEGATIVE_IMAGE":"negative_image","NEGATIVE_CONFIG":"negative_config"}
        for env,key in bindings.items():
            if flow.count("      "+env+": ${{ matrix."+key+" }}")!=1:raise ValueError("Review changed Debian floor matrix binding")
        for fragment in ('runs-on: ${{ matrix.runner }}', 'BLOOD_CPU: generic', '--proto \'=https\' --tlsv1.2 --retry 3 "$COMPILER_URL"', 'echo "$COMPILER_SHA  $td/blood.tar.gz" | sha256sum -c -', 'docker pull --platform "linux/$ARCH" "$image"', 'test "$(docker image inspect "$image" --format \'{{.Id}}\')" = "$config"', '--network none --cgroupns private', '--read-only --cap-drop ALL --security-opt no-new-privileges', '--mount "type=bind,source=$td/inputs,target=/inputs,readonly"', '--mount "type=bind,source=$GITHUB_WORKSPACE,target=/repo,readonly"', '/bin/sh /repo/tests/debian_floor_container.sh "$role" "$binsha"', 'python3 tests/verify_debian_floor.py --binary'):
            if fragment not in flow:raise ValueError("Review changed Debian floor qualification invocation")
    # Container script is separately reviewed as part of the witness.
    # Same workflow for all four exact platform OCI objects.
    return [{"name":"Docker Official Debian "+("12 bookworm-slim" if role=="positive" else "11 bullseye-slim")+" (linux/"+arch+")",
        "image":row[role+"_image"],"manifest_sha256":row[role+"_image"].split("sha256:")[1],
        "config_sha256":row[role+"_config"].split("sha256:")[1],"index_sha256":DEBIAN_FLOOR_INDEX[role],
        "platform":"linux/"+arch,"version_label":"12 bookworm-slim" if role=="positive" else "11 bullseye-slim",
        "license":"Debian base image packages have individual licenses; no redistribution or bundled image",
        "identity_source":"https://registry-1.docker.io/v2/library/debian/manifests/"+("bookworm-slim" if role=="positive" else "bullseye-slim"),
        "upstream":"https://github.com/debuerreotype/docker-debian-artifacts",
        "scope":"optional disposable nonroot network-none exact Debian userspace loader qualification only; no bundled runtime, kernel floor or physical GPU claim",
        "archive_sha256":None,"advisory_coordinate":None,"advisory_coverage_guaranteed":False,
        "script":script,"workflows":workflows,"pin_location":"workflow"} for arch,row in DEBIAN_FLOOR_MATRIX.items() for role in ("positive","negative")]

def reviewed_oci_images(root):
    path=root/ARCH_OCI["script"]
    source=ast.parse(path.read_text(encoding="utf-8"),filename=str(path))
    constants={}
    for node in source.body:
        if isinstance(node,ast.Assign):
            for target in node.targets:
                if isinstance(target,ast.Name) and target.id in ("IMAGE","IMAGE_ID"):
                    if target.id in constants or not isinstance(node.value,ast.Constant) or not isinstance(node.value.value,str):
                        raise ValueError("Review changed official Arch OCI pin")
                    constants[target.id]=node.value.value
    if constants!={"IMAGE":ARCH_OCI["image"],"IMAGE_ID":"sha256:"+ARCH_OCI["config_sha256"]} or not SHA256.fullmatch(ARCH_OCI["manifest_sha256"]):
        raise ValueError("Review changed official Arch OCI pin")
    for workflow in ARCH_OCI["workflows"]:
        if not re.search(r"(?m)^\s*python3\s+tests/verify_arch_pacman\.py\s+--packager\s",(root/workflow).read_text()):
            raise ValueError("Review changed hosted Arch qualification invocation")
    path=root/OPENCODE_OCI["script"]
    source=ast.parse(path.read_text(encoding="utf-8"),filename=str(path))
    constants={}
    for node in source.body:
        if isinstance(node,ast.Assign):
            for target in node.targets:
                if isinstance(target,ast.Name) and target.id in ("IMAGE","IMAGE_ID"):
                    if target.id in constants or not isinstance(node.value,ast.Constant) or not isinstance(node.value.value,str):
                        raise ValueError("Review changed official OpenCode qualification OCI pin")
                    constants[target.id]=node.value.value
    if constants!={"IMAGE":OPENCODE_OCI["image"],"IMAGE_ID":"sha256:"+OPENCODE_OCI["config_sha256"]}:
        raise ValueError("Review changed official OpenCode qualification OCI pin")
    for workflow in OPENCODE_OCI["workflows"]:
        if not re.search(r"(?m)^\s*python3\s+tests/verify_opencode_docker\.py\s+--inputs\s",(root/workflow).read_text()):
            raise ValueError("Review changed hosted OpenCode Docker qualification invocation")
    path=root/CODEX_OCI["script"]
    source=ast.parse(path.read_text(encoding="utf-8"),filename=str(path))
    constants={}
    for node in source.body:
        if isinstance(node,ast.Assign):
            for target in node.targets:
                if isinstance(target,ast.Name) and target.id in ("IMAGE","IMAGE_ID"):
                    if target.id in constants or not isinstance(node.value,ast.Constant) or not isinstance(node.value.value,str):
                        raise ValueError("Review changed official Codex qualification OCI pin")
                    constants[target.id]=node.value.value
    if constants!={"IMAGE":CODEX_OCI["image"],"IMAGE_ID":"sha256:"+CODEX_OCI["config_sha256"]}:
        raise ValueError("Review changed official Codex qualification OCI pin")
    for workflow in CODEX_OCI["workflows"]:
        if not re.search(r"(?m)^\s*python3\s+tests/verify_codex_docker\.py\s+--inputs\s",(root/workflow).read_text()):
            raise ValueError("Review changed hosted Codex Docker qualification invocation")
    return [ARCH_OCI.copy(),OPENCODE_OCI.copy(),reviewed_fedora_oci(root),CODEX_OCI.copy(),reviewed_nix_oci(root),reviewed_aider_oci(root),reviewed_mlock_oci(root),reviewed_debian_manager_oci(root),*reviewed_debian_floor_oci(root)]

# Optional exact official CPU NF4 oracle wheel pins. The +cpu wheel is
# not an exact PyPI ecosystem coordinate; keep it separate from queried pins.
BNB_CPU_PINS = [{'requirement': 'filelock==4.7.0', 'sha256': '4683ff145006a0a568ae9ebcacedab5b7c36974ff1852beb8d24eb543b68769b', 'license': 'MIT', 'scope': 'optional hosted actual CPU NF4 quantizer oracle only; no bundled runtime, no external package required by native engine'}, {'requirement': 'typing-extensions==4.15.0', 'sha256': 'f0fa19c6845758ab08074a0cfa8b7aecb71c999ca73d62883bc25cc018c4e548', 'license': 'PSF-2.0', 'scope': 'optional hosted actual CPU NF4 quantizer oracle only; no bundled runtime, no external package required by native engine'}, {'requirement': 'sympy==1.14.0', 'sha256': 'e091cc3e99d2141a0ba2847328f5479b05d94a6635cb96148ccb3f34671bd8f5', 'license': 'BSD-3-Clause', 'scope': 'optional hosted actual CPU NF4 quantizer oracle only; no bundled runtime, no external package required by native engine'}, {'requirement': 'mpmath==1.3.0', 'sha256': 'a0b2b9fe80bbcd81a6647ff13108738cfb482d481d826cc0e02f5b35e5c88d2c', 'license': 'BSD-3-Clause', 'scope': 'optional hosted actual CPU NF4 quantizer oracle only; no bundled runtime, no external package required by native engine'}, {'requirement': 'networkx==3.6', 'sha256': 'cdb395b105806062473d3be36458d8f1459a4e4b98e236a66c3a48996e07684f', 'license': 'BSD-3-Clause', 'scope': 'optional hosted actual CPU NF4 quantizer oracle only; no bundled runtime, no external package required by native engine'}, {'requirement': 'jinja2==3.1.6', 'sha256': '85ece4451f492d0c13c5dd7c13a64681a86afae63a5f347908daf103ce6d2f67', 'license': 'BSD-3-Clause', 'scope': 'optional hosted actual CPU NF4 quantizer oracle only; no bundled runtime, no external package required by native engine'}, {'requirement': 'markupsafe==3.0.3', 'sha256': 'd6dd0be5b5b189d31db7cda48b91d7e0a9795f31430b7f271219ab30f1d3ac9d', 'license': 'BSD-3-Clause', 'scope': 'optional hosted actual CPU NF4 quantizer oracle only; no bundled runtime, no external package required by native engine'}, {'requirement': 'fsspec==2026.9.0', 'sha256': '8dd6e646e99ea382bd85f97a45e6b526a442d79423a7dc673f1e2756d05fcb5f', 'license': 'BSD-3-Clause', 'scope': 'optional hosted actual CPU NF4 quantizer oracle only; no bundled runtime, no external package required by native engine'}, {'requirement': 'setuptools==84.2.1', 'sha256': 'ca140b45d5325a9478f880e351484f62fef15f336462e449ca0c03c873d589c2', 'license': 'MIT', 'scope': 'optional hosted actual CPU NF4 quantizer oracle only; no bundled runtime, no external package required by native engine'}, {'requirement': 'packaging==25.0', 'sha256': '29572ef2b1f17581046b3a2227d5c611fb25ec70ca1ba8554b24b0e69331a484', 'license': 'Apache-2.0 OR BSD-2-Clause', 'scope': 'optional hosted actual CPU NF4 quantizer oracle only; no bundled runtime, no external package required by native engine'}, {'requirement': 'numpy==2.3.5', 'sha256': '0d8163f43acde9a73c2a33605353a4f1bc4798745a8b1d73183b28e5b435ae28', 'license': 'BSD-3-Clause plus bundled wheel notices', 'scope': 'optional hosted actual CPU NF4 quantizer oracle only; no bundled runtime, no external package required by native engine'}, {'requirement': 'bitsandbytes==0.51.0', 'sha256': '9ba3e1fdb5744408447501cdd47f65a348fe32701f4e93dc15e4896bff678fe4', 'license': 'MIT; native wheel notices not independently qualified', 'scope': 'optional hosted actual CPU NF4 quantizer oracle only; no bundled runtime, no external package required by native engine', 'official_wheel_url': 'https://files.pythonhosted.org/packages/e8/15/89ced4ff66a257326286e1bc0e95066d880fb468c3d376dbbec6300745bf/bitsandbytes-0.51.0-py3-none-manylinux_2_24_x86_64.whl'}]
BNB_TORCH_CPU = {'requirement': 'torch @ https://download-r2.pytorch.org/whl/cpu/torch-2.16.0%2Bcpu-cp312-cp312-manylinux_2_28_x86_64.whl', 'version': '2.16.0+cpu', 'sha256': '3fbb45061f100b1ecc181ae0f4cae84f485569b51b59d069dff1127e2afb199e', 'license': 'Apache-2.0 AND Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause AND BSL-1.0 AND ISC AND MIT AND Zlib (official CPU wheel metadata)', 'scope': 'optional hosted actual CPU NF4 quantizer oracle only; no bundled runtime, no external package required by native engine', 'advisory_coordinate': None, 'upstream_candidate': {'package': {'ecosystem': 'PyPI', 'name': 'torch'}, 'version': '2.16.0'}, 'coverage_guaranteed': False}

def reviewed_bnb_cpu(root):
    expected=[f"{x['requirement']} --hash=sha256:{x['sha256']}" for x in BNB_CPU_PINS[:-1]]
    expected.append(f"{BNB_TORCH_CPU['requirement']} --hash=sha256:{BNB_TORCH_CPU['sha256']}")
    b=BNB_CPU_PINS[-1]
    expected.append(f"bitsandbytes @ {b['official_wheel_url']} --hash=sha256:{b['sha256']}")
    actual=(root/"tests/bnb-cpu-oracle-requirements.lock").read_text().splitlines()
    if actual!=expected:raise ValueError("Review changed optional BNB CPU oracle pin")
    workflow=(root/".github/workflows/bnb-nf4-qualification.yml").read_text()
    for command in ("--no-deps --only-binary=:all: --require-hashes -r tests/bnb-cpu-oracle-requirements.lock",'-m pip check','tests/verify_bnb_nf4.py --binary'):
        if command not in workflow:raise ValueError("Review changed hosted BNB CPU qualification invocation")
    full=(root/".github/workflows/bnb-nf4-full-qualification.yml").read_text()
    for command in ("--no-deps --only-binary=:all: --require-hashes -r tests/bnb-cpu-oracle-requirements.lock",'-m pip check','tests/verify_bnb_full.py --binary','--source-revision'):
        if command not in full:raise ValueError("Review changed hosted full BNB CPU qualification invocation")
    return BNB_CPU_PINS,BNB_TORCH_CPU

def inventory(root):
    root = pathlib.Path(root)
    pkg = (root/"package.blood").read_text()
    if not re.search(r'toolchain:\s*"0\.0\.28"',pkg):
        raise ValueError("Unreviewed BLOOD toolchain")
    # package declaration currently has no package dependency list.
    if re.search(r"\b(dependencies|deps):",pkg):
        raise ValueError("Review new native package dependencies")
    pocl_pins = "pocl-opencl-icd=5.0-2.1build3 libpocl2t64=5.0-2.1build3 libpocl2-common=5.0-2.1build3 ocl-icd-libopencl1=2.3.2-1build1"
    if ("sudo apt-get install -y --no-install-recommends "+pocl_pins) not in (root/".github/workflows/native-ci.yml").read_text():
        raise ValueError("Review changed explicit hosted CPU ICD package pins")
    sdk = tomllib.loads((root/"sdk/python/pyproject.toml").read_text())
    if sdk["project"]["dependencies"] != []:
        raise ValueError("Review new SDK runtime dependency")
    if sdk["build-system"]["requires"] != ["setuptools>=84.1.0"]:
        raise ValueError("Review changed SDK build dependencies")
    expected_build_pins = [
        {"requirement":"setuptools==84.1.0","sha256":"5231689c6ac8156cd155cfb98c3fd6fb252c3e7e9bd3d78b64d3c55f132624c9","license":"MIT"},
    ]
    pins = [line.strip() for line in (root/"sdk/python/build-requirements.lock").read_text().splitlines() if line.strip() and not line.startswith("#")]
    if pins != [f"{p['requirement']} --hash=sha256:{p['sha256']}" for p in expected_build_pins]:
        raise ValueError("Review changed SDK build-only wheel pins")
    oracle_pin={"requirement":"numpy==2.3.5","sha256":"0d8163f43acde9a73c2a33605353a4f1bc4798745a8b1d73183b28e5b435ae28","license":"BSD-3-Clause plus bundled wheel notices","scope":"independent numeric oracle only; CPython 3.12 Linux x86-64"}
    oracle_lines=[line.strip() for line in (root/"tests/reference-oracle-requirements.lock").read_text().splitlines() if line.strip() and not line.startswith("#")]
    if oracle_lines != [f"{oracle_pin['requirement']} --hash=sha256:{oracle_pin['sha256']}"]:
        raise ValueError("Review changed reference numeric oracle pin")
    unigram_pin={"requirement":"sentencepiece==0.2.1","sha256":"0cdfecef430d985f1c2bcbfff3defd1d95dae876fbd0173376012d2d7d24044b","license":"Apache-2.0","scope":"independent tokenizer reference test only; CPython 3.12 Linux x86-64"}
    unigram_lines=[line.strip() for line in (root/"tests/unigram-reference-requirements.lock").read_text().splitlines() if line.strip() and not line.startswith("#")]
    if unigram_lines != [f"{unigram_pin['requirement']} --hash=sha256:{unigram_pin['sha256']}"]:
        raise ValueError("Review changed reference Unigram pin")
    schema_pins = [
        {"requirement":"attrs==26.1.0","sha256":"c647aa4a12dfbad9333ca4e71fe62ddc36f4e63b2d260a37a8b83d2f043ac309","license":"MIT","scope":"independent JSON Schema validation test only; CPython 3.12 Linux x86-64"},
        {"requirement":"jsonschema==4.26.0","sha256":"d489f15263b8d200f8387e64b4c3a75f06629559fb73deb8fdfb525f2dab50ce","license":"MIT","scope":"independent JSON Schema validation test only; CPython 3.12 Linux x86-64"},
        {"requirement":"jsonschema-specifications==2025.9.1","sha256":"98802fee3a11ee76ecaca44429fda8a41bff98b00a0f2838151b113f210cc6fe","license":"MIT","scope":"independent JSON Schema validation test only; CPython 3.12 Linux x86-64"},
        {"requirement":"referencing==0.37.0","sha256":"381329a9f99628c9069361716891d34ad94af76e461dcb0335825aecc7692231","license":"MIT","scope":"independent JSON Schema validation test only; CPython 3.12 Linux x86-64"},
        {"requirement":"rpds-py==2026.6.3","sha256":"ecabd69db66de867690f9797f2f8fa27ba501bbc24540cbdbdc649cd15888ba6","license":"MIT and bundled wheel notices","scope":"independent JSON Schema validation test only; CPython 3.12 Linux x86-64"},
        {"requirement":"typing-extensions==4.16.0","sha256":"481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8","license":"PSF-2.0","scope":"independent JSON Schema validation test only; CPython 3.12 Linux x86-64"},
    ]
    schema_lines=[line.strip() for line in (root/"tests/jsonschema-requirements.lock").read_text().splitlines() if line.strip() and not line.startswith("#")]
    if schema_lines != [f"{x['requirement']} --hash=sha256:{x['sha256']}" for x in schema_pins]:
        raise ValueError("Review changed JSON Schema test-only wheel pins")
    upstream_sdk_pins = [{'requirement': 'openai==3.77.0', 'sha256': 'c3681a5d0a06f008d4f7e739305813d51a860b6344aa8271846315f1fab8929d', 'license': 'Apache-2.0', 'scope': 'optional independent local upstream SDK witness only; selected official wheel; inherited host dependency versions separately observed'}, {'requirement': 'anthropic==2.25.0', 'sha256': '59470fb899e8312fccb0b63314d97787f8b5ac2b2298cf4c8c21afd29a010f2e', 'license': 'Apache-2.0', 'scope': 'optional independent local upstream SDK witness only; selected official wheel; inherited host dependency versions separately observed'}, {'requirement': 'jiter==0.21.0', 'sha256': '3fcc29e0ed1e29888b5309ff1e36fa93214b3192dd6cc618bdc345057f198b85', 'license': 'MIT', 'scope': 'optional independent local upstream SDK witness only; selected official wheel; inherited host dependency versions separately observed'}, {'requirement': 'sniffio==1.3.1', 'sha256': '2f6da418d1f1e0fddd844478f41680e794e6051915791a034ff65e5f100525a2', 'license': 'MIT OR Apache-2.0', 'scope': 'optional independent local upstream SDK witness only; selected official wheel; inherited host dependency versions separately observed'}, {'requirement': 'docstring-parser==0.18.0', 'sha256': 'b3fcbed555c47d8479be0796ef7e19c2670d428d72e96da63f3a40122860374b', 'license': 'MIT', 'scope': 'optional independent local upstream SDK witness only; selected official wheel; inherited host dependency versions separately observed'}, {'requirement': 'httpx2==2.18.4', 'sha256': '4927c24567c854a0dc8b36fdfad0c112145d201b6471da55e033bb12a1a7f689', 'license': 'BSD-3-Clause AND MIT', 'scope': 'optional independent local upstream SDK witness only; selected official wheel; inherited host dependency versions separately observed'}, {'requirement': 'httpcore2==2.18.4', 'sha256': 'e9f94085143ae194800c2bc0278a4be9e313cab3924ee456471f3fd05145cc4e', 'license': 'BSD-3-Clause', 'scope': 'optional independent local upstream SDK witness only; selected official wheel; inherited host dependency versions separately observed'}, {'requirement': 'truststore==0.10.5', 'sha256': '9aaaedaefaf06d8b206278cf8b5012bc897f485a874503501e12d776df78951c', 'license': 'MIT', 'scope': 'optional independent local upstream SDK witness only; selected official wheel; inherited host dependency versions separately observed'}, {'requirement': 'opentelemetry-api==1.46.2', 'sha256': 'fabde235081afc2c5a5203d5df75e15297720295c423a6258ac729b60d6ac15e', 'license': 'Apache-2.0', 'scope': 'optional independent local upstream SDK witness only; selected official wheel; inherited host dependency versions separately observed'}]
    upstream_lines=[line.strip() for line in (root/"tests/upstream-sdk-requirements.lock").read_text().splitlines() if line.strip() and not line.startswith("#")]
    if upstream_lines != [f"{x['requirement']} --hash=sha256:{x['sha256']}" for x in upstream_sdk_pins]:
        raise ValueError("Review changed optional upstream SDK witness wheel pins")
    upstream_wheels=json.loads((root/"docs/upstream-sdk-wheel-lock.json").read_text())
    if len(upstream_wheels)!=len(upstream_sdk_pins) or any(y["project"]+"=="+y["version"]!=x["requirement"] or y["sha256"]!=x["sha256"] or not y["url"].startswith("https://files.pythonhosted.org/") or y["metadata_url"]!=f"https://pypi.org/pypi/{y['project']}/{y['version']}/json" for x,y in zip(upstream_sdk_pins,upstream_wheels)):
        raise ValueError("Review changed optional upstream SDK official wheel identity")
    licenses = {p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in LICENSES}
    actions, artifacts = {}, {}
    for path in sorted((root/".github/workflows").glob("*.y*ml")):
        s = path.read_text()
        rel = str(path.relative_to(root))
        for action in ACTION.findall(s):
            if action not in ACTIONS or not SHA1.fullmatch(action.split("@")[-1]):
                raise ValueError("Unreviewed or floating action: "+action)
            actions.setdefault(action,[]).append(rel)
        # Review the exact pinned shell qualification entry point as part
        # of its invoking workflow, rather than losing its model/tool pins
        # when extracting long commands into independently scheduled lanes.
        if rel==".github/workflows/qwen-qualification.yml":
            shell="scripts/qualify-qwen.sh"
            for lane in ("qwen2","qwen3-setup","qwen3-auto","qwen3-post"):
                if f"bash {shell} {lane}" not in s:raise ValueError("Missing Qwen qualification lane: "+lane)
            s+="\n"+(root/shell).read_text()
        for u in sorted(set(URL.findall(s))):
            if "/releases/download/" not in u and "/resolve/" not in u and not u.startswith("https://raw.githubusercontent.com/") and not u.startswith("https://archive.ubuntu.com/ubuntu/pool/") and not u.startswith("https://snapshot.ubuntu.com/ubuntu/"):
                continue
            if u not in ARTIFACTS: raise ValueError("Unreviewed workflow artifact: "+u)
            digest, _, _ = ARTIFACTS[u]
            if digest not in s: raise ValueError("Missing reviewed digest: "+u+" in "+rel)
            artifacts.setdefault(u,[]).append(rel)
    langchain_witness_files = {
        "tests/langchain-sdk-requirements.lock":"270e4de69d40f8879aaf38cd9d7b76dc8cee68542988933de93ab4d563eb2d2f",
        "docs/langchain-sdk-wheel-lock.json":"84c4135a76d62ab5cc6da5e02c0303c3bc36a33f4dd0da2dbd93d75ce5312bf7",
        "docs/langchain-sdk-runtime-versions.json":"01f39716b97d2f04f87d6b7526329cab500d0a4baee3e65b72363822e972b199",
    }
    for path, digest in langchain_witness_files.items():
        if hashlib.sha256((root/path).read_bytes()).hexdigest()!=digest:
            raise ValueError("Review changed optional LangChain witness lock: "+path)
    langchain_wheels=json.loads((root/"docs/langchain-sdk-wheel-lock.json").read_text())
    langchain_pins=[]
    for wheel in langchain_wheels:
        if not SHA256.fullmatch(wheel["sha256"]):raise ValueError("LangChain wheel hash")
        langchain_pins.append({"requirement":wheel["project"]+"=="+wheel["version"],"sha256":wheel["sha256"],"license":"optional upstream wheel; no redistribution, release license review pending","scope":"isolated optional actual consumer witness only"})
    jinja_pins=[
        {"requirement":"Jinja2==3.1.6","sha256":"85ece4451f492d0c13c5dd7c13a64681a86afae63a5f347908daf103ce6d2f67","license":"BSD-3-Clause","scope":"independent optional template oracle only"},
        {"requirement":"MarkupSafe==3.0.4","sha256":"8e124f974786f831d6043728e38296969d3579db8896fe004682f5758e613581","license":"BSD-3-Clause","scope":"independent optional template oracle only"},
    ]
    jinja_lines=[line.strip() for line in (root/"tests/jinja-oracle-requirements.lock").read_text().splitlines() if line.strip() and not line.startswith("#")]
    if jinja_lines!=[f"{x['requirement']} --hash=sha256:{x['sha256']}" for x in jinja_pins]:raise ValueError("Review changed Jinja oracle pins")
    jinja_wheels=json.loads((root/"docs/jinja-oracle-wheel-lock.json").read_text())
    if [(x["project"]+"=="+x["version"],x["sha256"]) for x in jinja_wheels]!=[(x["requirement"],x["sha256"]) for x in jinja_pins]:raise ValueError("Jinja wheel metadata mismatch")
    llamaindex_witness_files={
        "tests/llamaindex-sdk-requirements.lock":"252a54137ffb1a5d3fe3e9931aa72b132423f5f2580cb1f9f81906230119bd3c",
        "docs/llamaindex-sdk-wheel-lock.json":"ac7e9ce8412362b2f99a138be053469ef86b2dcba4c895d4dbbfd892c4b279b3",
        "docs/llamaindex-sdk-host-dependency-versions.json":"ee1ceb8aad6dadf22878464f09007ff524676c7c447e92853d2b4300b582f136",
    }
    for path,digest in llamaindex_witness_files.items():
        if hashlib.sha256((root/path).read_bytes()).hexdigest()!=digest:raise ValueError("Review changed optional LlamaIndex witness lock: "+path)
    llamaindex_wheels=json.loads((root/"docs/llamaindex-sdk-wheel-lock.json").read_text())
    llamaindex_pins=[]
    for wheel in llamaindex_wheels:
        if not SHA256.fullmatch(wheel["sha256"]) or not wheel["url"].startswith("https://files.pythonhosted.org/") or wheel["metadata_url"]!=f"https://pypi.org/pypi/{wheel['project']}/{wheel['version']}/json":raise ValueError("LlamaIndex wheel identity")
        llamaindex_pins.append({"requirement":wheel["project"]+"=="+wheel["version"],"sha256":wheel["sha256"],"license":"optional upstream wheel; no redistribution, release license review pending","scope":"isolated optional actual consumer witness only"})
    if (root/"tests/llamaindex-sdk-requirements.lock").read_text().splitlines()!=[f"{x['requirement']} --hash=sha256:{x['sha256']}" for x in llamaindex_pins]:raise ValueError("LlamaIndex wheel lock mismatch")
    browser_ui_pins=[{'requirement': 'playwright==1.62.0', 'sha256': 'ba33bae6a13b3d9d354c751cb618af357d20fe1d57767cbcce52079bbef17ad3', 'license': 'Apache-2.0; bundled Node/driver notices not independently qualified', 'scope': 'optional hosted native catalog browser witness only; exact CPython 3.12 Linux x86-64 wheel; runner Chrome observed, not bundled'}, {'requirement': 'pyee==13.0.1', 'sha256': 'af2f8fede4171ef667dfded53f96e2ed0d6e6bd7ee3bb46437f77e3b57689228', 'license': 'MIT', 'scope': 'optional hosted native catalog browser witness only; exact CPython 3.12 Linux x86-64 wheel; runner Chrome observed, not bundled'}, {'requirement': 'greenlet==3.5.5', 'sha256': '147b25a42e5ca5be3d42356e8f608b37af715a1c196e9bf9d1627f3341adfe1d', 'license': 'MIT AND PSF-2.0', 'scope': 'optional hosted native catalog browser witness only; exact CPython 3.12 Linux x86-64 wheel; runner Chrome observed, not bundled'}, {'requirement': 'typing-extensions==4.16.0', 'sha256': '481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8', 'license': 'PSF-2.0', 'scope': 'optional hosted native catalog browser witness only; exact CPython 3.12 Linux x86-64 wheel; runner Chrome observed, not bundled'}]
    browser_ui_wheels=json.loads((root/"docs/catalog-ui-browser-wheel-lock.json").read_text())
    if len(browser_ui_wheels)!=len(browser_ui_pins) or any(y["project"]+"=="+y["version"]!=x["requirement"] or y["sha256"]!=x["sha256"] or y["license"]!=x["license"] or not y["url"].startswith("https://files.pythonhosted.org/") or y["metadata_url"]!=f"https://pypi.org/pypi/{y['project']}/{y['version']}/json" for x,y in zip(browser_ui_pins,browser_ui_wheels)):raise ValueError("Catalog UI browser wheel metadata mismatch")
    if (root/"tests/catalog-ui-browser-requirements.lock").read_text().splitlines()!=[f"{x['requirement']} --hash=sha256:{x['sha256']}" for x in browser_ui_pins]:raise ValueError("Catalog UI browser wheel lock mismatch")
    bnb_pins,bnb_torch=reviewed_bnb_cpu(root)
    aider_release,aider_metadata=reviewed_aider_release(root)
    return {"schema":1,"scope":"repository-declared dependencies, source attribution and direct CI qualification inputs",
            "runtime":{"engine":"BLOOD 0.0.28","native_external_packages":[],
                       "sdk_runtime_dependencies":[],"optional_gpu_loader":"system OpenCL; optional, no forced driver SDK",
                       "optional_linux_process_filter":"system libseccomp.so.2 (LGPL-2.1); dynamically loaded only for explicit offline sandbox; not bundled or required for ordinary inference",
                       "optional_linux_blas_output":"preinstalled exact Linux x86-64 /usr/lib/x86_64-linux-gnu/blas/libblas.so.3.12.1 SHA-256 2b3fdbf8e9daa85ce62e449b9738cad4c8b50ba220342f51501c9ade19670895; explicit Tiny CBLAS output projection only; system library not bundled or required for ordinary inference",
                       "optional_downloader_transport":"Linux /usr/bin/curl (curl license) and /usr/bin/df (GNU coreutils GPL-3.0-or-later), explicit public-model acquisition only; not bundled or mandatory for local inference",
                       "os_libs":"platform C runtime/loader and OS system libraries; not an OS-transitive SBOM"},
            "build":{"sdk_build_only":expected_build_pins,"numeric_oracle_test_only":[oracle_pin],"unigram_reference_test_only":[unigram_pin],"jsonschema_test_only":schema_pins,"upstream_sdk_optional_test_only":upstream_sdk_pins,
                     "catalog_ui_browser_optional_test_only":browser_ui_pins,"bnb_cpu_optional_test_only":bnb_pins,"bnb_torch_cpu_optional_wheel":bnb_torch,"aider_optional_release_pin":[aider_release],"aider_dynamic_wheelhouse_metadata":aider_metadata,"jinja_oracle_optional_test_only":jinja_pins,"langchain_optional_wheel_pins":langchain_pins,
                     "llamaindex_optional_wheel_pins":llamaindex_pins,"llamaindex_optional_witness":{"files":llamaindex_witness_files,"scope":"isolated optional observed Linux local consumer qualification only; official wheels not bundled, no CI or ALTRA runtime dependency, release license/OSV qualification not asserted"},
                     "langchain_optional_witness":{"files":langchain_witness_files,"scope":"isolated optional observed Linux local consumer qualification only; official wheels not bundled, no CI or ALTRA runtime dependency, release license/OSV qualification not asserted"},
                     "optional_local_signing":"system OpenSSL Ed25519 signature creation only when explicitly provided a private local key; native BLOOD verifies detached signature; no key bundled, no release publishing",
                     "toolchain":"BLOOD v0.0.28, exact platform archive SHA-256; clang-19 host compiler where required; OS build tools are host-provisioned",
                     "opencl_cpu_qualification":{"direct_signed_ubuntu_noble_package_pins":pocl_pins,"scope":"optional hosted software CPU ICD verification only; no bundled ICD, physical GPU or complete transitive dependency qualification"}},
            "licenses":licenses,
            "actions":[{"pin":a,"license":ACTIONS[a],"workflows":sorted(set(w))} for a,w in sorted(actions.items())],
            "git_sources":reviewed_git_sources(root),
            "oci_images":reviewed_oci_images(root),
            "artifacts":[{"url":u,"sha256":ARTIFACTS[u][0],"license":ARTIFACTS[u][1],"scope":ARTIFACTS[u][2],"workflows":w} for u,w in sorted(artifacts.items())],
            "review":{"upstream_changes":"explicit developer review before any lock change; no auto-upgrades",
                      "model_weights_bundled":False,"comparator_runtime_required":False,"release_sbom_or_signing":False}}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--check",action="store_true",help="Compare deterministic inventory with reviewed lock")
    p.add_argument("--root",type=pathlib.Path,default=ROOT)
    a=p.parse_args()
    try:
        value=json.dumps(inventory(a.root),sort_keys=True,indent=2)+"\n"
        if a.check:
            if (a.root/"docs/dependencies.lock.json").read_text()!=value:
                raise ValueError("Inventory changed; review and explicitly regenerate lock")
            print("Dependency inventory matches reviewed lock")
        else: print(value,end="")
    except (OSError, ValueError, KeyError) as e:
        print(f"Inventory refused: {e}",file=sys.stderr);return 2
    return 0
if __name__=="__main__": sys.exit(main())
