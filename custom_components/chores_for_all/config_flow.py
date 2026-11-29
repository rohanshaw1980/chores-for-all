"""Config flow for Chores for All."""

from homeassistant.config_entries import ConfigFlow

from .const import DOMAIN


class ChoresForAllConfigFlow(ConfigFlow, domain=DOMAIN):
    """One-click setup. Everything else is configured in the Chores panel."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="Chores for All", data={})
        return self.async_show_form(step_id="user")
