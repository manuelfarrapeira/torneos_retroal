from core.games import list_games, get_game_media, remove_game, get_catalog


def get_games():
    return list_games()


def get_game_file(filename):
    return get_game_media(filename)


def delete_game(game_id):
    return remove_game(game_id)


def get_games_catalog():
    return get_catalog()
