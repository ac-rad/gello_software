from typing import Any, Dict, Optional, Protocol, Sequence

import numpy as np


class Agent(Protocol):
    def act(self, obs: Dict[str, Any]) -> np.ndarray:
        """Returns an action given an observation.

        Args:
            obs: observation from the environment.

        Returns:
            action: action to take on the environment.
        """
        raise NotImplementedError


class DummyAgent(Agent):
    def __init__(self, num_dofs: int):
        self.num_dofs = num_dofs

    def act(self, obs: Dict[str, Any]) -> np.ndarray:
        return np.zeros(self.num_dofs)


class RelativeAgent(Agent):
    """Drive the follower by the leader's motion since start, not its absolute pose.

    On the first ``act`` call the leader's output and the follower's measured
    ``obs["joint_positions"]`` are captured as their zeros; afterwards the action is
    ``follower_start + (leader_now - leader_start)``. The first action is therefore the
    follower's own pose, so nothing moves at start-up. Indices in ``absolute_indices``
    (the gripper) pass the leader's value through unchanged.
    """

    def __init__(self, agent: Agent, absolute_indices: Sequence[int] = ()):
        self.agent = agent
        self.absolute_indices = list(absolute_indices)
        self._leader_start: Optional[np.ndarray] = None
        self._follower_start: Optional[np.ndarray] = None

    def act(self, obs: Dict[str, Any]) -> np.ndarray:
        leader = np.asarray(self.agent.act(obs), dtype=float)
        if self._leader_start is None or self._follower_start is None:
            follower = np.asarray(obs["joint_positions"], dtype=float)
            assert (
                follower.shape == leader.shape
            ), f"leader dim {leader.shape} != follower dim {follower.shape}"
            self._leader_start = leader.copy()
            self._follower_start = follower.copy()
            print(
                f"Relative teleop zeros: leader {np.round(leader, 3)}, "
                f"follower {np.round(follower, 3)}"
            )
        action = self._follower_start + (leader - self._leader_start)
        action[self.absolute_indices] = leader[self.absolute_indices]
        return action


class BimanualAgent(Agent):
    def __init__(self, agent_left: Agent, agent_right: Agent):
        self.agent_left = agent_left
        self.agent_right = agent_right

    def act(self, obs: Dict[str, Any]) -> np.ndarray:
        left_obs = {}
        right_obs = {}
        for key, val in obs.items():
            L = val.shape[0]
            half_dim = L // 2
            assert L == half_dim * 2, f"{key} must be even, something is wrong"
            left_obs[key] = val[:half_dim]
            right_obs[key] = val[half_dim:]
        return np.concatenate(
            [self.agent_left.act(left_obs), self.agent_right.act(right_obs)]
        )
