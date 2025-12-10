from echolalia.commands.admin_commands import (
    set_admin, activate_channel, deactivate_channel,
    list_active_channels, list_channels, hunger_command, check_status, set_status,
    creature_command, consume_command, regurgitate_command,
    as_command, remove_channel, doppelganger_command, set_hunger, check_status, doppelspeak_command
)
from echolalia.commands.user_commands import (
    add_name, remove_name, set_bio, set_preferred_name,
    set_pronouns, add_fear, remove_fear, help_command,
    about_command, show_setting, edit_setting,
    get_my_info, names_command, my_names, my_bio,
    info_command, list_fears, my_fears, remember_user, forget_user, admin_check
)
from echolalia.commands.helpers import find_user, admin_only, optional_admin_arg, send_chunked_message


def setup_commands(bot):
    """
    Register the selected commands to the config.
    """
    bot.add_command(set_admin)
    bot.add_command(activate_channel)
    bot.add_command(deactivate_channel)
    bot.add_command(remove_channel)
    bot.add_command(list_active_channels)
    bot.add_command(list_channels)
    bot.add_command(hunger_command)
    bot.add_command(set_hunger)
    bot.add_command(check_status)
    bot.add_command(set_status)
    bot.add_command(creature_command)
    bot.add_command(consume_command)
    bot.add_command(regurgitate_command)
    bot.add_command(doppelganger_command)
    bot.add_command(doppelspeak_command)
    bot.add_command(as_command)

    bot.add_command(add_name)
    bot.add_command(remove_name)
    bot.add_command(set_bio)
    bot.add_command(set_preferred_name)
    bot.add_command(set_pronouns)
    bot.add_command(add_fear)
    bot.add_command(remove_fear)
    bot.add_command(remember_user)
    bot.add_command(forget_user)

    bot.add_command(help_command)
    bot.add_command(about_command)
    bot.add_command(show_setting)
    bot.add_command(edit_setting)
    bot.add_command(get_my_info)
    bot.add_command(info_command)
    bot.add_command(my_names)
    bot.add_command(names_command)
    bot.add_command(my_bio)
    bot.add_command(list_fears)
    bot.add_command(my_fears)
    bot.add_command(admin_check)


__all__ = ['setup_commands', 'find_user', 'admin_only', 'optional_admin_arg']