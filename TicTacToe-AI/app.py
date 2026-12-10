import math
import os
import secrets

from flask import Flask, render_template, request, jsonify, session

app = Flask(__name__)

app.config.update(
    SECRET_KEY=os.environ.get("TICTACTOE_SECRET_KEY") or secrets.token_hex(32),
    SESSION_COOKIE_NAME="tictactoe_session",
    SESSION_COOKIE_SAMESITE="Lax",
)


def check_winner(board):
    """
    Checks the current state of the board to determine if there's a winner or a tie.
    
    Args:
        board (list): The current 9-element list representing the Tic-Tac-Toe board.
        
    Returns:
        str: 'X' if human wins, 'O' if AI wins, 'tie' if the board is full with no winner,
             or None if the game is still ongoing.
    """
    # Define all possible winning combinations (rows, columns, and diagonals).
    lines = [
        [0, 1, 2], [3, 4, 5], [6, 7, 8],  # Rows
        [0, 3, 6], [1, 4, 7], [2, 5, 8],  # Columns
        [0, 4, 8], [2, 4, 6]              # Diagonals
    ]
    
    # Iterate through each winning line to check if any player has won.
    # A player wins if all three positions in a line are occupied by their symbol
    # and that symbol is not empty.

    
    for line in lines:
        if board[line[0]] == board[line[1]] == board[line[2]] != '':
            return board[line[0]]
    
    if '' not in board:
        return 'tie'
    return None

def get_available_moves(board):
    """Return list of empty positions on the board"""
    return [i for i, spot in enumerate(board) if spot == '']

def minimax(board, is_maximizing, alpha, beta, ai_symbol, human_symbol):
    """
    Implements the Minimax algorithm with Alpha-Beta pruning to find the optimal move.
    This function recursively evaluates all possible game states.

    Args:
        board (sequence): The current Tic-Tac-Toe board, left untouched.
        ai_symbol (str): The mark to play, X or O.
        is_maximizing (bool): True if it's the AI's turn (maximizing player), False if it's the human's turn (minimizing player).
        alpha (float): The best score that the maximizer currently can guarantee at this level or above.
        ai_symbol (str): The AI mark.
        human_symbol (str): The opposite mark.
        beta (float): The best score that the minimizer currently can guarantee at this level or above.

    Returns:
        int: The score of the current board state from the perspective of the AI.
             (1 for AI win, -1 for human win, 0 for tie).
    """
    # Check for terminal states (win, lose, or tie) to determine the score.
    result = check_winner(board)
    
    # Base cases: If the game has ended, return the corresponding score.
    if result == ai_symbol:
        return 1  # AI wins, return a positive score
    elif result == human_symbol:
        return -1 # Human wins, return a negative score
    elif result == 'tie':
        return 0  # It's a tie, return a neutral score
        
    # If it's the AI's turn (maximizing player).
    if is_maximizing:
        best_score = -math.inf # Initialize best_score to negative infinity
        # Iterate through all available moves.
        for move in get_available_moves(board):
            board[move] = ai_symbol # Make the move for the AI
            # Recursively call minimax for the next turn (minimizing player).
            score = minimax(board, False, alpha, beta, ai_symbol, human_symbol)
            board[move] = ''   # Undo the move (backtrack) for exploring other branches
            best_score = max(score, best_score) # Update best_score with the maximum score found
            alpha = max(alpha, best_score)       # Update alpha (maximizer's best option)
            # Alpha-Beta Pruning: If beta is less than or equal to alpha, 
            # it means the current branch won't be chosen by the minimizing player,
            # so we can stop exploring this branch.
            if beta <= alpha:
                break
        return best_score
    # If it's the human's turn (minimizing player).
    else:
        best_score = math.inf  # Initialize best_score to positive infinity
        # Iterate through all available moves.
        for move in get_available_moves(board):
            board[move] = human_symbol # Make the move for the human
            # Recursively call minimax for the next turn (maximizing player).
            score = minimax(board, True, alpha, beta, ai_symbol, human_symbol)
            board[move] = ''    # Undo the move (backtrack)
            best_score = min(score, best_score) # Update best_score with the minimum score found
            beta = min(beta, best_score)        # Update beta (minimizer's best option)
            # Alpha-Beta Pruning: If beta is less than or equal to alpha, 
            # it means the current branch won't be chosen by the maximizing player,
            # so we can stop exploring this branch.
            if beta <= alpha:
                break
        return best_score

def get_best_move(board, ai_symbol):
    """
    Determines the best possible move for the AI player using the minimax algorithm.
    It iterates through all available moves, simulates each move, and evaluates it
    using the minimax function to find the move that yields the highest score for the AI.

    Args:
        board (sequence): The current Tic-Tac-Toe board, left untouched.
        ai_symbol (str): The mark to play, X or O.

    Returns:
        int: The index of the best move for the AI.
    """
    human_symbol = "O" if ai_symbol == "X" else "X"
    board = list(board)  # Search mutations stay on a private copy.
    best_score = -math.inf
    best_move = None       # Initialize best_move to None.
    
    # Iterate over all empty spots on the board.
    for move in get_available_moves(board):
        board[move] = ai_symbol # Simulate making the AI's move.
        # Call minimax to evaluate this move. We assume the human will play optimally (minimizing).
        score = minimax(board, False, -math.inf, math.inf, ai_symbol, human_symbol)
        board[move] = ''   # Undo the move to restore the board to its original state for the next iteration.
        
        # If the score from this move is better than the current best_score, update best_score and best_move.
        if score > best_score:
            best_score = score
            best_move = move
            
    return best_move

@app.route('/')
def home():
    """
    Renders the main game page.
    This is the entry point for the web application.
    """
    return render_template('index.html')

@app.route('/set-symbol', methods=['POST'])
def set_symbol():
    """Choose a mark and begin a fresh game for this browser."""
    payload = request.get_json(silent=True)
    symbol = payload.get('symbol') if isinstance(payload, dict) else None
    if symbol not in ('X', 'O'):
        return jsonify({'error': 'Choose X or O'}), 400
    session['human'] = symbol
    session['board'] = [''] * 9
    return jsonify({'success': True})


def game_response(board, human_symbol, *, save=False):
    if save:
        session['board'] = board  # Reassign so Flask knows the session changed.
    winner = check_winner(board)
    return jsonify({
        'board': board,
        'gameOver': winner is not None,
        'winner': winner,
        'currentPlayer': human_symbol if winner is None else None,
    })


@app.route('/make-move', methods=['POST'])
def make_move():
    """Apply a player move or the AI's opening move to this browser's game."""
    human_symbol = session.get('human')
    if human_symbol is None:
        return jsonify({'error': 'Choose a symbol to start'}), 409
    ai_symbol = 'O' if human_symbol == 'X' else 'X'
    board = list(session['board'])
    if check_winner(board) is not None:
        return game_response(board, human_symbol)
    position = request.json.get('position')

    if position is None:
        if ai_symbol != 'X' or any(board):
            return jsonify({'error': 'The AI can only open an empty game when playing X'}), 409
    else:
        position = int(position)
        if board[position] != '':
            return jsonify({'error': 'Invalid move'})
        board[position] = human_symbol
        if check_winner(board) is not None:
            return game_response(board, human_symbol, save=True)

    ai_move = get_best_move(board, ai_symbol)
    if ai_move is not None:
        board[ai_move] = ai_symbol
    return game_response(board, human_symbol, save=True)


# Entry point for running the Flask application.
if __name__ == '__main__':
    # Run the Flask app in debug mode, accessible from any IP address on port 5000.
    # debug=True allows for automatic reloading on code changes and provides a debugger.
    app.run(debug=True, host="0.0.0.0", port=5000)
