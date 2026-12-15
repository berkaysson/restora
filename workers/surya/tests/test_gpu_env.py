from restora_surya.gpu_env import ROCM_EFFICIENT_ATTENTION, configure_gpu_env


def test_enables_rocm_efficient_attention_by_default():
    env = {}
    configure_gpu_env(env)
    assert env[ROCM_EFFICIENT_ATTENTION] == "1"


def test_keeps_a_value_the_user_set():
    env = {ROCM_EFFICIENT_ATTENTION: "0"}
    configure_gpu_env(env)
    assert env[ROCM_EFFICIENT_ATTENTION] == "0"
